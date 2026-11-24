"""Pinned-model runners for the approved two-snapshot prediction task."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from sklearn.metrics import average_precision_score

from .config import Config
from .finbert import run_finbert
from .fixed_horizon import require_october_html, text_frame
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


def run(cfg: Config, name: str, masked=False, limit=None, backend="cuda"):
    """Use binary status, not survival-time classes; pin the base, adapter and retriever."""
    require_october_html(cfg)
    frame = text_frame(cfg)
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
        cfg.finbert_epochs, cfg.finbert_max_len = 2, 192
        return run_finbert(cfg, frame, selection=average_precision_score)

    model, mode = RUNS[name]
    # Resume only against the same data and model revisions. Limit/masking
    # outputs are separate from the full Q1–Q3 inputs.
    spec = json.dumps({"models": cfg.models[model], "embedding": EMBEDDING_REVISION, "seed": cfg.seed,
                       "mode": name, "limit": limit, "masked": masked, "prompt": [TASK, OUTCOME],
                       "backend": backend, "retriever": cfg.retriever, "max_words": cfg.max_words,
                       "example_words": cfg.example_words, "n_icl": cfg.n_icl_examples,
                       "n_rag": cfg.n_rag_neighbours}, sort_keys=True)
    # Held-out labels are never needed to generate prompts or scores.
    rows = frame.drop(columns="survive").to_csv(index=False)
    rows += frame.loc[frame["split"].eq("train"), "survive"].to_csv(index=False)
    suffix = hashlib.sha256((spec + rows).encode()).hexdigest()[:12]
    model_cache = cfg.cache_dir
    if masked or limit:
        # Point these files at independent directories, not the core comparison folder.
        cfg = Config(cfg.root / ("masked" if masked else "smoke"), seed=cfg.seed,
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=[*RUNS, "finbert"])
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--mask", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--backend", choices=["cuda", "mlx"], default="cuda")
    args = parser.parse_args()
    run(Config(args.root), args.name, masked=args.mask, limit=args.limit, backend=args.backend)
