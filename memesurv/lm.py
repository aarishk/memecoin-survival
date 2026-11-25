"""Score coins with a causal language model by comparing P("Yes") with P("No").

One code path serves FinGPT (Llama-2 + LoRA adapter), FinMA and the open
general-purpose model. The score is P(Yes) / (P(Yes) + P(No)) for the first
answer token, which gives a continuous value for AUROC without asking the
model to invent a probability.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .config import Config
from .prompts import as_instruction_prompt, build_user_prompt
from .retrieval import Retriever


def answer_token_ids(tok) -> tuple[list[int], list[int]]:
    """Token ids whose text is exactly yes / no (any case, with or without a leading space)."""
    def ids(words):
        found = set()
        for w in words:
            for prefix in ("", " "):
                enc = tok.encode(prefix + w, add_special_tokens=False)
                if enc and tok.decode([enc[0]]).strip().lower() == w.lower():
                    found.add(enc[0])
            for piece in (w, "▁" + w, "Ġ" + w):       # SentencePiece / BPE space markers
                i = tok.convert_tokens_to_ids(piece)
                if isinstance(i, int) and i >= 0 and i != tok.unk_token_id:
                    found.add(i)
        return sorted(found)

    yes, no = ids(["Yes", "yes", "YES"]), ids(["No", "no", "NO"])
    if not yes or not no or set(yes) & set(no):
        raise RuntimeError(f"Could not find clean Yes/No tokens for this tokenizer (yes={yes}, no={no}).")
    return yes, no


class YesNoScorer:
    def __init__(self, model_id: str, adapter_id: str | None = None, style: str = "chat",
                 revision: str | None = None, tokenizer_fallback: str | None = None,
                 four_bit: bool | None = None, max_prompt_tokens: int = 3500,
                 adapter_revision: str | None = None, device_map=None, use_safetensors=None, **_):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.style = style
        self.max_prompt_tokens = max_prompt_tokens
        try:
            self.tok = AutoTokenizer.from_pretrained(model_id, revision=revision)
        except Exception as e:                         # some older repos ship incomplete tokenizer files
            if not tokenizer_fallback:
                raise
            print(f"Tokenizer for {model_id} failed to load ({type(e).__name__}); using {tokenizer_fallback}.")
            self.tok = AutoTokenizer.from_pretrained(tokenizer_fallback)
        cuda = torch.cuda.is_available()
        four_bit = cuda if four_bit is None else four_bit
        kwargs = {"revision": revision}
        if use_safetensors is not None:
            kwargs["use_safetensors"] = use_safetensors
        if four_bit:                                   # fits a 7B model on a free Colab T4
            from transformers import BitsAndBytesConfig
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16)
            kwargs["device_map"] = "auto" if device_map is None else device_map
            self.model = AutoModelForCausalLM.from_pretrained(model_id, **kwargs)
        elif cuda:
            try:
                self.model = AutoModelForCausalLM.from_pretrained(model_id, dtype=torch.float16,
                                                                  device_map="auto", **kwargs)
            except TypeError:                          # older transformers
                self.model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=torch.float16,
                                                                  device_map="auto", **kwargs)
        else:
            self.model = AutoModelForCausalLM.from_pretrained(model_id, **kwargs)
        if adapter_id:
            from peft import PeftModel
            self.model = PeftModel.from_pretrained(self.model, adapter_id, revision=adapter_revision)
        self.model.eval()
        self.device = next(self.model.parameters()).device
        self.yes_ids, self.no_ids = answer_token_ids(self.tok)
        if style == "chat" and not getattr(self.tok, "chat_template", None):
            self.style = "instruction"

    # -- prompt -> token ids ----------------------------------------------
    def encode(self, user_prompt: str):
        if self.style == "chat":
            text = self.tok.apply_chat_template([{"role": "user", "content": user_prompt}],
                                                tokenize=False, add_generation_prompt=True)
            return self.tok(text, return_tensors="pt", add_special_tokens=False)
        return self.tok(as_instruction_prompt(user_prompt), return_tensors="pt")

    def _fit_prompt(self, build_prompt):
        scale = 1.0
        while True:
            enc = self.encode(build_prompt(scale))
            n = enc["input_ids"].shape[1]
            if n <= self.max_prompt_tokens or scale < 0.2:
                break
            scale *= 0.75
        if n > self.max_prompt_tokens:                 # last resort: keep the end, which holds the question
            enc = {k: v[:, -self.max_prompt_tokens:] for k, v in enc.items()}
        return enc

    def score(self, build_prompt) -> tuple[float, float, int]:
        """Return (P(yes) share, probability mass on yes+no, prompt tokens)."""
        torch = self.torch
        enc = self._fit_prompt(build_prompt)
        enc = {k: v.to(self.device) for k, v in enc.items() if k in ("input_ids", "attention_mask")}
        with torch.no_grad():
            logits = self.model(**enc, logits_to_keep=1).logits[0, -1].float()
        probs = torch.softmax(logits, dim=-1)
        p_yes = probs[self.yes_ids].sum().item()
        p_no = probs[self.no_ids].sum().item()
        mass = p_yes + p_no
        return p_yes / mass if np.isfinite(mass) and mass > 0 else float("nan"), mass, enc["input_ids"].shape[1]

    def close(self):
        del self.model
        if self.torch.cuda.is_available():
            self.torch.cuda.empty_cache()


# ---------------------------------------------------------------------------
# Example selection
# ---------------------------------------------------------------------------
def fixed_examples(train: pd.DataFrame, n: int, seed: int) -> list[dict]:
    """n class-balanced training coins, the same for every query (in-context learning)."""
    half = n // 2
    pos = train[train["survive"] == 1].sample(min(half, int((train["survive"] == 1).sum())), random_state=seed)
    neg = train[train["survive"] == 0].sample(min(n - len(pos), int((train["survive"] == 0).sum())), random_state=seed)
    mixed = pd.concat([pos, neg]).sample(frac=1.0, random_state=seed)      # interleave the classes
    return mixed.to_dict("records")


def retrieved_examples(retriever: Retriever, train: pd.DataFrame, queries: pd.DataFrame, k: int) -> list[list[dict]]:
    """Take the best-matching coin from each of k distinct training site groups."""
    recs = train.to_dict("records")
    query_strings = queries.get("retrieval_query", queries["text"]).tolist()
    result = []
    for ranked in retriever.query(query_strings, len(recs)):
        sites = {}
        for i in ranked:
            sites.setdefault(recs[i]["site_group"], recs[i])
            if len(sites) == k:
                break
        result.append(list(sites.values()))
    return result


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------
def run_lm(cfg: Config, df: pd.DataFrame, model_name: str, mode: str = "zero",
           splits: tuple = ("val", "test"), scorer: YesNoScorer | None = None, limit: int | None = None,
           cache_suffix: str = "", retriever_revision: str | None = None) -> pd.DataFrame:
    """Score validation and test coins with one model in one mode. Resumable.

    df: output of splits.text_frame (token_id, split, survive, text, name, symbol).
    Writes predictions/<model>_<mode>.csv.
    """
    if mode not in ("zero", "icl", "rag"):
        raise ValueError("mode must be 'zero', 'icl' or 'rag'")
    spec = dict(cfg.models[model_name])
    tag = f"{model_name}_{mode}"
    train = df[df["split"] == "train"].reset_index(drop=True)
    target = df[df["split"].isin(splits)].reset_index(drop=True)
    if limit:
        target = target.head(limit)

    examples_for = [None] * len(target)
    if mode == "icl":
        fixed = fixed_examples(train, cfg.n_icl_examples, cfg.seed)
        examples_for = [fixed] * len(target)
    elif mode == "rag":
        train = train.sort_values("token_id").reset_index(drop=True)
        retriever = Retriever(cfg.retriever, revision=retriever_revision).fit(train["text"].tolist())
        examples_for = retrieved_examples(retriever, train, target, cfg.n_rag_neighbours)

    cache = cfg.cache(f"lm_{tag}{cache_suffix}.jsonl")
    done = {}
    if cache.exists():
        for line in open(cache):
            try:
                rec = json.loads(line)
                done[rec["token_id"]] = rec
            except json.JSONDecodeError:
                pass
    own_scorer = scorer is None
    todo = [i for i in range(len(target)) if target.loc[i, "token_id"] not in done]
    if todo:
        if own_scorer:
            spec.setdefault("max_prompt_tokens", cfg.max_prompt_tokens)
            scorer = YesNoScorer(**spec)
        with open(cache, "a") as f:
            for j, i in enumerate(todo, 1):
                coin = target.loc[i].to_dict()
                ex = examples_for[i]

                def build(scale, coin=coin, ex=ex):
                    return build_user_prompt(coin, mode, ex, max(60, int(cfg.max_words * scale)),
                                             max(40, int(cfg.example_words * scale)))

                score, mass, n_tok = scorer.score(build)
                rec = {"token_id": coin["token_id"], "score": score if np.isfinite(score) else None,
                       "answer_mass": mass if np.isfinite(mass) else None, "prompt_tokens": n_tok}
                f.write(json.dumps(rec) + "\n")
                f.flush()
                done[coin["token_id"]] = rec
                if j % 50 == 0 or j == len(todo):
                    print(f"  [{tag}] {j}/{len(todo)}")
        if own_scorer:
            scorer.close()

    out = target[["token_id", "split"]].copy()
    for col in ("score", "answer_mass"):
        out[col] = pd.to_numeric([done[t][col] for t in out["token_id"]], errors="coerce")
    out["parse_ok"] = np.isfinite(out["score"])
    destination = cfg.preds_dir / f"{tag}.csv"
    pending = destination.with_suffix(".tmp")
    out.to_csv(pending, index=False)
    pending.replace(destination)
    low = float((out["answer_mass"] < 0.5).mean())
    print(f"[{tag}] scored {len(out)} coins; mean P(Yes) share {out['score'].mean():.3f}; "
          f"{low:.0%} of prompts put under half their probability on Yes/No"
          + ("  (expected in demo mode: the tiny models are random)" if low > 0.3 and cfg.demo else
             "  <- the model is not following the answer format well" if low > 0.3 else ""))
    return out
