"""Offline fixtures: synthetic MemeChain data, mock snapshots and sample model outputs."""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from .config import EVM_CHAINS, SNAPSHOT_DATE, Config
from .survival import CUTOFFS, END_DATE, PREDICTION_COLUMNS, PROBABILITY_COLUMNS, SURVIVAL_COLUMNS

GOOD = ("audited contract liquidity locked roadmap team doxxed utility staking partnership community governance "
        "transparent treasury listing exchange charity tokenomics burn verified multisig whitepaper milestones").split()
BAD = ("moon 1000x guaranteed presale pump lambo quick profit gem stealth launch no tax ape now fomo "
       "millionaire rocket easy money airdrop hurry last chance").split()
FILLER = ("the coin token meme fun dog cat frog buy sell swap chart holders supply welcome join our telegram "
          "and twitter for news about project on chain with you we are best new next big").split()
NAMES = ["Doge", "Pepe", "Shiba", "Floki", "Kitty", "Moon", "Trump", "Grok", "Frog", "Baby", "Safe", "Turbo",
         "Mega", "Astro", "Pixel", "Wojak", "Bonk", "Neko", "Elon", "Rocket"]
PARKED = "<html><head><title>Domain for sale</title></head><body>This domain is for sale. Buy this domain today.</body></html>"
JS_ONLY = "<html><head><title>App</title><script>var a=1;</script></head><body><div id='root'></div><noscript>You need to enable JavaScript to run this app.</noscript></body></html>"


def _address(rng, chain: str) -> str:
    if chain in EVM_CHAINS:
        return "0x" + "".join(rng.choice(list("0123456789abcdefABCDEF"), 40))
    return "".join(rng.choice(list("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"), 44))


def _page(rng, name: str, quality: float) -> str:
    p_good = 1 / (1 + np.exp(-1.2 * quality))
    words = []
    for _ in range(int(rng.integers(80, 260))):
        u = rng.random()
        words.append(rng.choice(FILLER) if u < 0.55 else rng.choice(GOOD) if u < 0.55 + 0.45 * p_good else rng.choice(BAD))
    body = " ".join(words)
    return (f"<html><head><title>{name} official site</title><meta name='description' content='{name} meme coin'>"
            f"<style>.x{{color:red}}</style><script>console.log('tracking');</script></head><body><nav>Home Buy Chart</nav>"
            f"<h1>{name}</h1><p>{body}</p><footer>Copyright 2024</footer></body></html>")


def make_synthetic_dataset(cfg: Config, n: int = 4000, seed: int = 7) -> Path:
    """Write CSVs and html_web_pages.zip with the same names and columns as MemeChain."""
    rng = np.random.default_rng(seed)
    root = cfg.raw_dir / "data"
    if (root / "confirmed_meme_coins.csv").exists():
        return root
    root.mkdir(parents=True, exist_ok=True)
    chains = rng.choice(["ethereum", "bsc", "solana", "base"], n, p=[0.3, 0.25, 0.3, 0.15])
    platform_names = {"ethereum": "ethereum", "bsc": "binance-smart-chain", "solana": "solana", "base": "base"}
    quality = rng.normal(0, 1, n)
    rows, truth, html_files = [], {}, {}
    site_pool = []
    for i in range(n):
        chain, q = chains[i], quality[i]
        addr = _address(rng, chain)
        name = f"{rng.choice(NAMES)}{rng.choice(NAMES)}{'' if rng.random() < 0.7 else ' Inu'}"
        sym = re.sub(r"[^A-Z]", "", name.upper())[:5]
        has_date = rng.random() < 0.91
        age = float(rng.exponential(250)) if rng.random() < 0.8 else float(rng.uniform(0, 30))
        created = pd.Timestamp(SNAPSHOT_DATE) - pd.to_timedelta(age, unit="D")
        active = has_date and rng.random() < (0.72 if age > 3 else 0.9) * (0.75 + 0.15 * (q > 0))
        mcap = float(np.exp(rng.normal(9.5 + 1.2 * q, 1.8)))
        vol = float(mcap * np.exp(rng.normal(-3 + 0.4 * q, 1.2)))
        has_site = rng.random() < 1 / (1 + np.exp(-(0.6 + 0.5 * q)))
        site_ok = has_site and rng.random() < 1 / (1 + np.exp(-(-0.5 + 0.8 * q)))
        domain = f"{name.lower().replace(' ', '')}{i}.{rng.choice(['com', 'xyz', 'io', 'fun'])}"
        html = None
        if site_ok:
            u = rng.random()
            if u < 0.08:
                html = PARKED
            elif u < 0.18:
                html = JS_ONLY
            elif u < 0.24 and site_pool:                 # same project on another chain: shared site
                domain, html = site_pool[int(rng.integers(len(site_pool)))]
            else:
                html = _page(rng, name, q)
                site_pool.append((domain, html))
        rows.append(dict(symbol=sym, name=name, platform=platform_names[chain], address=addr, chain=chain,
                         has_date=has_date, created=created, active=active, price=mcap / 1e9, market_cap=mcap,
                         volume=vol, website=f"https://www.{domain}/" if has_site else np.nan,
                         twitter=f"https://x.com/{sym}{i}" if rng.random() < 1 / (1 + np.exp(-(0.3 + 0.6 * q))) else np.nan,
                         telegram=f"https://t.me/{sym}{i}" if rng.random() < 0.55 else np.nan,
                         discord=f"https://discord.gg/{i}" if rng.random() < 0.12 + 0.1 * (q > 1) else np.nan,
                         domain=domain if has_site else np.nan,
                         registrar=rng.choice(["GoDaddy.com, LLC", "NameCheap, Inc.", "Cloudflare, Inc.", "Tucows", "Dynadot"]) if has_site else np.nan,
                         expiry=(pd.Timestamp(SNAPSHOT_DATE) + pd.to_timedelta(rng.uniform(20, 300) + 250 * (q > 0.5), unit="D")) if has_site else pd.NaT,
                         logo=rng.random() < 1 / (1 + np.exp(-(-0.3 + 0.7 * q))), html=html))
        # Ground truth for the mock exchange API
        key = f"{chain}|{addr.lower() if chain in EVM_CHAINS else addr}"
        p_alive = 1 / (1 + np.exp(-(-2.6 + 1.1 * q + 0.25 * (np.log(mcap) - 9.5)))) if active else 0.01
        u = rng.random()
        if u < p_alive:
            n_pairs = 34 if rng.random() < 0.05 else int(rng.integers(1, 4))   # a few coins have many pools
            pairs = [{"vol": float(np.exp(rng.normal(8, 1.5)) + 150), "liq": float(np.exp(rng.normal(10, 1.2)) + 1500)}]
            pairs += [{"vol": float(rng.uniform(0, 80)), "liq": float(rng.uniform(1100, 4000) if n_pairs > 30 else rng.uniform(0, 900))}
                      for _ in range(n_pairs - 1)]
            if n_pairs > 30:                             # the one live pool is the least liquid one
                pairs[0]["liq"] = 1050.0
            flips = rng.random() < 0.04                  # alive in the first check only
        else:
            v = rng.random()
            pairs = ([] if v < 0.6 else [{"vol": 0.0, "liq": float(rng.uniform(0, 300))}] if v < 0.85
                     else [{"vol": float(rng.uniform(120, 400)), "liq": float(rng.uniform(5, 300))}])   # dust trading
            flips = False
        truth[key] = {"address": addr, "pairs": pairs, "flips": flips}

    d = pd.DataFrame(rows)
    d[["symbol", "name", "platform", "address"]].to_csv(root / "confirmed_meme_coins.csv", index=False)
    dated = d[d["has_date"]]
    pd.DataFrame({"address": dated["address"], "platform": dated["platform"],
                  "creation_date": dated["created"].dt.strftime("%Y-%m-%d %H:%M:%S")}
                 ).to_csv(root / "final_filtered_meme_coins.csv", index=False)
    act = d[d["active"]]
    pd.DataFrame({"address": act["address"], "platform": act["platform"], "price": act["price"],
                  "market_cap": act["market_cap"], "volume": act["volume"],
                  "creation_date": act["created"].dt.strftime("%Y-%m-%d")}).to_csv(root / "economic_info_data.csv", index=False)
    d[["address", "platform", "website", "twitter", "telegram", "discord"]].to_csv(root / "social_info.csv", index=False)
    web = d[d["website"].notna()]
    pd.DataFrame({"address": web["address"], "platform": web["platform"], "url": web["website"],
                  "registrar": web["registrar"], "expiration_date": web["expiry"].dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "chain_patrol_status": "ALLOWED", "domain_name": web["domain"]}).to_csv(root / "web_page_analysis.csv", index=False)
    pages = d[d["html"].notna()]
    paths = []
    with zipfile.ZipFile(root / "html_web_pages.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for r in pages.itertuples(index=False):
            fname = f"{r.chain}/{r.name.replace(' ', '_')}_{r.address}.html"
            z.writestr(fname, r.html)
            paths.append(f"data/html_web_pages/{fname}")       # prefix differs from the archive on purpose
    pd.DataFrame({"address": pages["address"].values, "platform": pages["platform"].values,
                  "html_path": paths}).to_csv(root / "html_web_pages_path.csv", index=False)
    lg = d[d["logo"]]
    pd.DataFrame({"address": lg["address"], "platform": lg["platform"],
                  "path": [f"logos_images/{c}/{n}_{a}.jpg" for c, n, a in zip(lg["chain"], lg["name"], lg["address"])]}
                 ).to_csv(root / "memes_with_image_paths.csv", index=False)
    cfg.cache("mock_truth.json").write_text(json.dumps(truth))
    return root


def make_synthetic_survival(cfg: Config, cohort: pd.DataFrame, snapshots: pd.DataFrame) -> pd.DataFrame:
    """Write fake dates only for a demo; D agrees with the mock two-snapshot labels."""
    if not cfg.demo:
        raise ValueError("Synthetic survival labels require demo mode.")
    rng = np.random.default_rng(cfg.seed)
    entry, end = pd.Timestamp(SNAPSHOT_DATE), pd.Timestamp(END_DATE)
    horizon = (end - entry).days
    out = cohort[["token_id", "chain"]].merge(snapshots[["token_id", "survive"]],
                                            on="token_id", validate="one_to_one", how="left")
    if out["survive"].isna().any():
        raise ValueError("Mock snapshots must cover the demo cohort.")
    alive = out.pop("survive").astype(bool).to_numpy()
    time = rng.integers(1, horizon, len(out))
    unknown = ~alive & (rng.random(len(out)) < 0.06)
    dates = entry + pd.to_timedelta(time, unit="D")
    out["entry_date"], out["end_date"] = SNAPSHOT_DATE, END_DATE
    out["last_active_date"] = dates.where(~(alive | unknown))
    out["event"] = (~alive).astype(int)
    out["time_days"] = pd.array(np.where(unknown, np.nan, np.where(alive, horizon, time)), dtype="Int64")
    out["date_known"] = ~unknown
    out["date_source"] = np.select([alive, unknown], ["snapshot", "none"], default="dune")
    category = np.select([alive, time < CUTOFFS[0], time < CUTOFFS[1]], ["D", "A", "B"], default="C")
    out["category"] = pd.Series(category, index=out.index).mask(unknown)
    out["alive_snapshots"] = alive
    out = out.loc[:, list(SURVIVAL_COLUMNS)]
    out.to_csv(cfg.cache("survival.csv"), index=False)
    return out


def write_mock_predictions(cfg: Config, split: pd.DataFrame) -> None:
    """Mock the new text prediction contract without using labels or teammates' legacy runners."""
    if not cfg.demo:
        raise ValueError("Mock predictions require demo mode.")
    out = split.loc[split["split"].isin(["val", "test"]), ["token_id", "split"]].copy()
    probs = np.random.default_rng(cfg.seed).dirichlet(np.ones(4), size=len(out))
    out[list(PROBABILITY_COLUMNS)] = probs
    out["score"] = probs @ np.arange(4)
    out["model"], out["setting"], out["parse_ok"] = "demo_text", "mock", True
    out.loc[:, list(PREDICTION_COLUMNS)].to_csv(cfg.preds_dir / "demo_text.csv", index=False)


# ---------------------------------------------------------------------------
# Mock DexScreener (same URLs and response shape as the real API)
# ---------------------------------------------------------------------------
class _Resp:
    def __init__(self, status, body, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}
        self.text = json.dumps(body)

    def json(self):
        return self._body


class MockDexScreener:
    def __init__(self, cfg: Config, tag: str = "a"):
        self.truth = json.loads(cfg.cache("mock_truth.json").read_text())
        self.second = tag != "a" and tag != "pilot"
        self.calls = 0

    def _pairs(self, chain: str, addr: str) -> list[dict]:
        t = self.truth.get(f"{chain}|{addr}")
        if not t:
            return []
        out = []
        for j, p in enumerate(t["pairs"]):
            vol = 0.0 if (self.second and t["flips"]) else p["vol"]
            out.append({"chainId": chain, "dexId": "mockswap", "pairAddress": f"{addr[:10]}-pool{j}",
                        "url": f"https://dexscreener.com/{chain}/{addr[:10]}-pool{j}",
                        "baseToken": {"address": t["address"], "name": "x", "symbol": "X"},   # original casing
                        "quoteToken": {"address": "QUOTE", "name": "Wrapped", "symbol": "W"},
                        "txns": {"h24": {"buys": int(vol > 0) * 3, "sells": int(vol > 0) * 2}},
                        "volume": {"h24": vol}, "liquidity": {"usd": p["liq"]} if p["liq"] > 0 else None,
                        "pairCreatedAt": 1700000000000})
        return out

    def get(self, url: str, timeout: int = 30):
        self.calls += 1
        if self.calls == 2:                                   # exercise the retry path once
            return _Resp(429, {"error": "rate limit"}, {"Retry-After": "0"})
        path = url.split("api.dexscreener.com", 1)[1]
        m = re.match(r"/tokens/v1/([^/]+)/(.+)$", path)
        if m:
            chain, addrs = m.group(1), m.group(2).split(",")
            assert len(addrs) <= 30, "more than 30 addresses in one call"
            pairs = [p for a in addrs for p in self._pairs(chain, a)]
            pairs.sort(key=lambda p: -((p.get("liquidity") or {}).get("usd") or 0))
            return _Resp(200, pairs[:30])                     # the real API caps the pairs it returns
        m = re.match(r"/token-pairs/v1/([^/]+)/([^/,]+)$", path)
        if m:
            return _Resp(200, self._pairs(m.group(1), m.group(2)))
        return _Resp(404, {})


# ---------------------------------------------------------------------------
# Tiny local models (random weights; no downloads)
# ---------------------------------------------------------------------------
def make_tiny_models(cfg: Config) -> dict:
    """Build a tiny BERT classifier, a tiny causal LM and a LoRA adapter for it."""
    import torch
    from tokenizers import Tokenizer, models, pre_tokenizers, processors
    from transformers import (BertConfig, BertForSequenceClassification, GPT2Config, GPT2LMHeadModel,
                              PreTrainedTokenizerFast)

    base = cfg.cache("tiny_models")
    paths = {"lm": base / "lm", "bert": base / "bert", "adapter": base / "adapter"}
    if all((p / "config.json").exists() or (p / "adapter_config.json").exists() for p in paths.values()):
        return {k: str(v) for k, v in paths.items()}
    torch.manual_seed(0)
    words = sorted(set(GOOD + BAD + FILLER + [n.lower() for n in NAMES] + [
        "yes", "no", "Yes", "No", "answer", "instruction", "coin", "website", "text", ":", ".", "?", "(", ")"]))

    def tokenizer(specials, bert: bool):
        vocab = {w: i for i, w in enumerate(specials + words)}
        tk = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))
        tk.pre_tokenizer = pre_tokenizers.Sequence([pre_tokenizers.Whitespace()])
        if bert:
            tk.post_processor = processors.TemplateProcessing(
                single="[CLS] $A [SEP]", special_tokens=[("[CLS]", vocab["[CLS]"]), ("[SEP]", vocab["[SEP]"])])
            return PreTrainedTokenizerFast(tokenizer_object=tk, unk_token="[UNK]", pad_token="[PAD]",
                                           cls_token="[CLS]", sep_token="[SEP]")
        return PreTrainedTokenizerFast(tokenizer_object=tk, unk_token="[UNK]", pad_token="[PAD]", eos_token="[EOS]")

    tok = tokenizer(["[PAD]", "[UNK]", "[EOS]"], bert=False)
    tok.chat_template = ("{% for m in messages %}{{ m['content'] }}{% endfor %}"
                         "{% if add_generation_prompt %} Answer:{% endif %}")
    lm = GPT2LMHeadModel(GPT2Config(vocab_size=len(tok), n_positions=4096, n_embd=32, n_layer=2, n_head=2,
                                    bos_token_id=tok.eos_token_id, eos_token_id=tok.eos_token_id))
    lm.save_pretrained(paths["lm"])
    tok.save_pretrained(paths["lm"])

    from peft import LoraConfig, get_peft_model
    peft_model = get_peft_model(GPT2LMHeadModel.from_pretrained(paths["lm"]),
                                LoraConfig(r=4, lora_alpha=8, target_modules=["c_attn"], task_type="CAUSAL_LM"))
    peft_model.save_pretrained(paths["adapter"])

    btok = tokenizer(["[PAD]", "[UNK]", "[CLS]", "[SEP]"], bert=True)
    bert = BertForSequenceClassification(BertConfig(
        vocab_size=len(btok), hidden_size=32, num_hidden_layers=2, num_attention_heads=2,
        intermediate_size=64, max_position_embeddings=128, num_labels=3))   # 3 labels, like FinBERT
    bert.save_pretrained(paths["bert"])
    btok.save_pretrained(paths["bert"])
    return {k: str(v) for k, v in paths.items()}


def demo_responder(prompt: str) -> str:
    """Stands in for the Groq API: a noisy number driven by a few keywords."""
    text = prompt.lower()
    score = 30 + 4 * sum(text.count(w) for w in ("audited", "locked", "roadmap")) - 3 * sum(
        text.count(w) for w in ("1000x", "guaranteed", "presale"))
    return f"{int(np.clip(score, 1, 99))}"
