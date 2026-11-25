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
BACKENDS = ("cuda", "mlx", "rocm")


def prompt_code_hash():
    """Identify the prompt, example selection and scoring implementations for resume."""
    source = Path(__file__).parent
    files = ("fixed_horizon_models.py", "lm.py", "prompts.py", "retrieval.py", "local_mlx.py")
    return hashlib.sha256(b"".join((source / name).read_bytes() for name in files)).hexdigest()


def validate_backend(torch, backend):
    hip = getattr(torch.version, "hip", None)
    if backend in ("cuda", "rocm") and not torch.cuda.is_available():
        raise RuntimeError(f"{backend.upper()} GPU is unavailable. Use --backend mlx on Apple Silicon.")
    if backend == "rocm" and not hip:
        raise RuntimeError("This PyTorch install is not built for ROCm.")
    if backend == "cuda" and hip:
        raise RuntimeError("This PyTorch install uses ROCm; pass --backend rocm.")


def rocm_preflight():
    """Exercise the AMD NF4 GPU kernel before downloading any model weights."""
    import torch

    validate_backend(torch, "rocm")
    from bitsandbytes import __version__ as bnb_version
    from bitsandbytes.nn import Linear4bit

    gpu = torch.cuda.get_device_properties(0)
    if gpu.total_memory < 10 * 2**30:
        raise RuntimeError(f"{gpu.name} has under 10 GiB of VRAM; pick the discrete AMD GPU.")
    with torch.inference_mode():
        layer = Linear4bit(64, 64, bias=False, compute_dtype=torch.float16, quant_type="nf4").to("cuda:0")
        x = torch.ones((32, 64), dtype=torch.float16, device="cuda:0")
        y = layer(x)
        torch.cuda.synchronize()
        if not y.is_cuda or not torch.isfinite(y).all().item():
            raise RuntimeError("ROCm NF4 test did not produce finite GPU scores.")
    return {"gpu": gpu.name, "vram_gib": round(gpu.total_memory / 2**30, 2), "torch": str(torch.__version__),
            "hip": str(torch.version.hip), "bitsandbytes": bnb_version, "nf4_gpu": True}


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
    if name in RUNS:
        validate_backend(torch, backend)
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
    if backend == "rocm":
        # ROCm exposes GPU devices through torch.cuda. Force the entire 4-bit
        # model onto the first visible AMD GPU rather than silently offload.
        cfg.models[model].update(four_bit=True, device_map={"": 0}, use_safetensors=True)
    # Resume only against the same data and model revisions. Limit/masking
    # outputs are separate from the full Q1–Q3 inputs.
    spec = json.dumps({"models": cfg.models[model], "embedding": EMBEDDING_REVISION, "seed": cfg.seed,
                       "mode": name, "limit": limit, "masked": masked, "name_only": name_only,
                       "prompt": [TASK, OUTCOME], "code_sha256": prompt_code_hash(),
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
    marker = cfg.out_dir / "prompted_backend.txt"
    if marker.is_file() and marker.read_text().strip() != backend:
        raise ValueError("Use a new run root to switch the prompted backend; don't mix its predictions.")
    code_marker = cfg.out_dir / "prompted_code_sha256.txt"
    digest = prompt_code_hash()
    if code_marker.is_file():
        if code_marker.read_text().strip() != digest:
            raise ValueError("Prompt/scoring code changed; use a new run root, not stale predictions.")
    elif any((cfg.preds_dir / f"{name}.csv").is_file() for name in RUNS):
        raise ValueError("Prompt/scoring code changed or is unrecorded; use a new run root.")
    code_marker.write_text(digest + "\n")
    marker.write_text(backend + "\n")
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
    parser.add_argument("name", choices=[*RUNS, "finbert", "suite", "rocm-preflight"])
    parser.add_argument("--root", type=Path)
    parser.add_argument("--mask", action="store_true")
    parser.add_argument("--name-only", action="store_true", help="Run the Q1 body-withheld comparison separately.")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--backend", choices=BACKENDS, default="cuda")
    args = parser.parse_args()
    if args.name == "rocm-preflight":
        print(json.dumps(rocm_preflight(), indent=2))
    elif args.root is None:
        parser.error("--root is required for model runs.")
    elif args.name == "suite":
        if args.limit or args.mask or args.name_only:
            parser.error("Use individual model commands for limits or ablations.")
        run_suite(Config(args.root), backend=args.backend)
    else:
        run(Config(args.root), args.name, masked=args.mask, limit=args.limit, backend=args.backend, name_only=args.name_only)
