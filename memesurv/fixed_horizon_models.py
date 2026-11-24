"""Pinned-model runners for the approved two-snapshot prediction task."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from time import perf_counter

from sklearn.metrics import average_precision_score

from .config import Config
from .finbert import run_finbert
from .fixed_horizon import baseline, evaluate, prediction_scores, require_october_html, select_on_validation, text_frame
from .lm import run_lm
from .prompts import OUTCOME, TASK

REVISIONS = {
    "finbert": {"revision": "4556d13015211d73dccd3fdd39d39232506f3e43", "use_safetensors": False},
    "fingpt": {"model_id": "NousResearch/Llama-2-7b-hf", "revision": "8efe6c9b93655b934e27bd9981e3ec13e55aee9d",
               "adapter_revision": "0e3fe7fc386a4c3ae2b45f36885c58d928f97300"},
    "qwen": {"revision": "bb46c15ee4bb56c5b63245ef50fd7637234d6f75"},
}
EMBEDDING_REVISION = "ea78891063587eb050ed4166b20062eaf978037c"
RUNS = {"qwen_zero": ("qwen", "zero"), "qwen_icl": ("qwen", "icl"), "qwen_rag": ("qwen", "rag"),
        "fingpt_zero": ("fingpt", "zero")}


def mask_names(frame):
    """Remove names and ticker symbols from the website and name fields in every split."""
    masked = frame.copy()
    for row in frame.itertuples():
        terms = sorted({v.strip() for v in (row.name, row.symbol) if isinstance(v, str) and v.strip()},
                       key=lambda v: (-len(v), v))
        if terms:
            pattern = r"(?<!\w)(?:" + "|".join(map(re.escape, terms)) + r")(?!\w)"
            masked.at[row.Index, "text"] = re.sub(pattern, "[COIN]", row.text, flags=re.IGNORECASE)
    masked["name"], masked["symbol"] = "[COIN]", ""
    return masked


def withhold_website_body(frame, *, finetuned=False):
    """Give the predictor names and tickers, but no target website content."""
    out = frame.copy()
    held = out["split"].ne("train")
    # For RAG, also remove target website text from the search query. The
    # training-only index and the retrieved examples retain their full text.
    names = out["name"].fillna("").astype(str)
    symbols = out["symbol"].fillna("").astype(str)
    out["retrieval_query"] = out["text"]
    out.loc[held, "retrieval_query"] = (names + " " + symbols).str.strip()
    out["text"] = "" if finetuned else out["text"].mask(held, "")
    return out


def run(cfg: Config, name: str, masked=False, limit=None, backend="cuda", name_only=False):
    """Use binary status, not survival-time classes; pin the base, adapter and retriever."""
    require_october_html(cfg)
    frame = text_frame(cfg)
    if name_only and (masked or limit):
        raise ValueError("The name-only comparison requires the full, unmasked split.")
    if name_only:
        frame = withhold_website_body(frame, finetuned=name == "finbert")
    if masked:
        if name not in RUNS or limit:
            raise ValueError("Masking requires a complete prompted model run.")
        frame = mask_names(frame)
    import torch
    if name in RUNS and backend == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable. Use --backend mlx on Apple Silicon or a CUDA GPU.")
    for model, settings in REVISIONS.items():
        cfg.models[model].update(settings)
    if name == "finbert":
        if limit:
            raise ValueError("FinBERT uses all frozen splits.")
        if name_only:
            cfg = Config(cfg.root / "name_only", seed=cfg.seed, models=cfg.models)
        cfg.finbert_epochs, cfg.finbert_max_len = 2, 192
        return run_finbert(cfg, frame, selection=average_precision_score)

    model, mode = RUNS[name]
    # Resume only against the same data and model revisions. Limit/masking
    # outputs are separate from the full Q1–Q3 inputs.
    spec = json.dumps({"models": cfg.models[model], "embedding": EMBEDDING_REVISION, "seed": cfg.seed,
                       "mode": name, "limit": limit, "masked": masked, "name_only": name_only,
                       "prompt": [TASK, OUTCOME],
                       "backend": backend, "retriever": cfg.retriever, "max_words": cfg.max_words,
                       "example_words": cfg.example_words, "n_icl": cfg.n_icl_examples,
                       "n_rag": cfg.n_rag_neighbours}, sort_keys=True)
    # Held-out labels are never needed to generate prompts or scores.
    rows = frame.drop(columns="survive").to_csv(index=False)
    rows += frame.loc[frame["split"].eq("train"), "survive"].to_csv(index=False)
    suffix = hashlib.sha256((spec + rows).encode()).hexdigest()[:12]
    model_cache = cfg.cache_dir
    if masked or limit or name_only:
        # Point these files at independent directories, not the core comparison folder.
        cfg = Config(cfg.root / ("masked" if masked else "name_only" if name_only else "smoke"), seed=cfg.seed,
                     models=cfg.models, retriever=cfg.retriever)
    kwargs = {"limit": limit, "cache_suffix": f"_{suffix}", "retriever_revision": EMBEDDING_REVISION}
    if backend != "mlx":
        return run_lm(cfg, frame, model, mode, **kwargs)
    from .local_mlx import MLXYesNoScorer

    scorer = MLXYesNoScorer(cfg.models[model], model_cache)
    try:
        return run_lm(cfg, frame, model, mode, scorer=scorer, **kwargs)
    finally:
        scorer.close()


def run_suite(cfg: Config, backend="mlx"):
    """Finish a verified run in order, reusing only complete, correctly aligned scores."""
    require_october_html(cfg)
    rows = text_frame(cfg).set_index("token_id").sort_index()
    expected = rows.loc[rows["split"].isin(["val", "test"]), "split"]
    if not all((cfg.preds_dir / f"{n}.csv").is_file() for n in ("indicators", "tfidf_text")):
        baseline(cfg)
    for n in ("indicators", "tfidf_text"):
        prediction_scores(cfg.preds_dir / f"{n}.csv", expected)

    def complete(name, variant="core"):
        pred_dir = cfg.preds_dir if variant == "core" else cfg.root / variant / "outputs" / "predictions"
        path = pred_dir / f"{name}.csv"
        if path.is_file():
            prediction_scores(path, expected)
            print(f"{variant}/{name}: verified completed file.")
            return
        begin = perf_counter()
        run(cfg, name, backend=backend, masked=variant == "masked", name_only=variant == "name_only")
        prediction_scores(path, expected)
        with (cfg.out_dir / "model_run_log.jsonl").open("a") as stream:
            stream.write(json.dumps({"model": name, "variant": variant, "backend": "torch" if name == "finbert" else backend,
                                     "seconds": perf_counter() - begin, "val_and_test_coins": len(expected)}) + "\n")

    for name in ("finbert", "qwen_zero", "fingpt_zero", "qwen_icl", "qwen_rag"):
        complete(name)
    choice = select_on_validation(cfg)
    complete(choice["best_text_model"], "name_only")
    complete(choice["best_prompted_model"], "masked")
    return evaluate(cfg)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=[*RUNS, "finbert", "suite"])
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--mask", action="store_true")
    parser.add_argument("--name-only", action="store_true", help="Run the Q1 body-withheld comparison separately.")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--backend", choices=["cuda", "mlx"], default="cuda")
    args = parser.parse_args()
    if args.name == "suite":
        if args.limit or args.mask or args.name_only:
            parser.error("Use individual model commands for limits or ablations.")
        run_suite(Config(args.root), backend=args.backend)
    else:
        run(Config(args.root), args.name, masked=args.mask, limit=args.limit, backend=args.backend, name_only=args.name_only)
