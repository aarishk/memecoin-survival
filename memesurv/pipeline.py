"""The project as a sequence of stages. The notebooks and run.py call these.

Order:  setup -> prepare -> pilot -> snapshot('a') -> [days later] snapshot('b') -> make_labels
        -> stage1 -> website_text -> split -> baseline -> finbert -> lm(...) -> groq -> evaluate
Each stage saves its output under cfg.cache_dir / cfg.out_dir and can be re-run safely.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import baseline as _baseline
from . import data, evaluate as _evaluate, features, labels as _labels, splits, survival, webtext
from .config import Config


def setup(root, demo: bool = False, **overrides) -> Config:
    """Create the config. demo=True builds the synthetic dataset and tiny local models."""
    cfg = Config(root=Path(root), demo=demo, **overrides)
    if demo:
        from .demo import make_synthetic_dataset, make_tiny_models
        make_synthetic_dataset(cfg)
        tiny = make_tiny_models(cfg)
        cfg.models = {
            "finbert": {"model_id": tiny["bert"]},
            "fingpt": {"model_id": tiny["lm"], "adapter_id": tiny["adapter"], "style": "instruction"},
            "finma": {"model_id": tiny["lm"], "style": "instruction", "max_prompt_tokens": 600},
            "qwen": {"model_id": tiny["lm"], "style": "chat"},
        }
        cfg.retriever = "tfidf"
        cfg.test_size, cfg.val_size = min(cfg.test_size, 150), min(cfg.val_size, 100)
        cfg.finbert_epochs, cfg.finbert_max_len, cfg.n_boot = 2, 128, 300
        print("DEMO MODE: synthetic data and mock DexScreener. Outputs go to", cfg.out_dir)
    return cfg


def prepare(cfg: Config) -> pd.DataFrame:
    """Download (real mode), merge the CSVs and build the warning-sign features."""
    if not cfg.demo:
        data.download_memechain(cfg)
    master = data.build_master(cfg)
    features.build_features(master).to_parquet(cfg.cache("features.parquet"), index=False)
    return master


def _active(cfg: Config) -> pd.DataFrame:
    m = data.load_master(cfg)
    return m[m["active_2024"]].reset_index(drop=True)


def pilot(cfg: Config, n: int = 100) -> pd.DataFrame:
    """Check n random active coins on DexScreener. Run this before the full snapshot."""
    act = _active(cfg)
    sample = act.sample(min(n, len(act)), random_state=cfg.seed)
    pairs = _labels.fetch_snapshot(cfg, sample, "pilot")
    s = _labels.summarise_snapshot(sample, pairs, cfg.vol_threshold, cfg.liq_threshold).merge(
        sample[["token_id", "chain"]], on="token_id")
    print(f"Pilot on {len(s)} coins: {s['found'].mean():.0%} still listed, {s['alive'].mean():.0%} alive "
          f"(volume >= ${cfg.vol_threshold:,.0f} and liquidity >= ${cfg.liq_threshold:,.0f}).")
    print(s.groupby("chain")["alive"].agg(coins="size", alive="sum").to_string())
    return s


def snapshot(cfg: Config, tag: str) -> pd.DataFrame:
    """Full DexScreener check of every active coin. tag 'a' now, tag 'b' a few days later."""
    if tag not in cfg.snapshot_tags:
        raise ValueError(f"tag must be one of {cfg.snapshot_tags}")
    return _labels.fetch_snapshot(cfg, _active(cfg), tag)


def make_labels(cfg: Config) -> pd.DataFrame:
    act = _active(cfg)
    lab = _labels.build_labels(cfg, act)
    if cfg.demo:
        from .demo import make_synthetic_survival
        if not lab["n_snapshots"].eq(2).all():
            raise ValueError("Run mock snapshots A and B before writing demo survival labels.")
        make_synthetic_survival(cfg, act, lab)
    print("\nSurvival rate under other cut-offs:")
    print(_labels.sensitivity_table(cfg, act).to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    _labels.audit_sample(cfg, act)
    return lab


def stage1(cfg: Config) -> dict:
    """Warning-sign model on all active coins, plus the survival charts."""
    feats = pd.read_parquet(cfg.cache("features.parquet"))
    lab = _labels.load_labels(cfg)
    res = _baseline.stage1_cross_validation(cfg, feats, lab)
    _evaluate.plot_stage1(cfg, data.load_master(cfg), lab)
    print("Charts saved in", cfg.fig_dir)
    return res


def website_text(cfg: Config) -> pd.DataFrame:
    return webtext.build_text_table(cfg, data.load_master(cfg))


def split(cfg: Config, force: bool = False) -> pd.DataFrame:
    text = pd.read_parquet(cfg.cache("website_text.parquet"))
    lab = survival.load_survival(cfg.cache("survival.csv"))
    return splits.make_splits(cfg, text, lab, data.load_master(cfg), force=force)


def text_frame(cfg: Config) -> pd.DataFrame:
    lab = survival.load_survival(cfg.cache("survival.csv"))
    return splits.text_frame(cfg, data.load_master(cfg), lab)


def baseline(cfg: Config) -> None:
    _baseline.predict_cox_heldout(cfg, pd.read_parquet(cfg.cache("features.parquet")),
                                  survival.load_survival(cfg.cache("survival.csv")), splits.load_splits(cfg))


def finbert(cfg: Config):
    from .finbert import run_finbert
    return run_finbert(cfg, text_frame(cfg))


def lm(cfg: Config, model: str, mode: str = "zero", limit: int | None = None):
    """model: 'fingpt', 'finma' or 'qwen'.  mode: 'zero', 'icl' or 'rag'."""
    from .lm import run_lm
    return run_lm(cfg, text_frame(cfg), model, mode, limit=limit)


def groq(cfg: Config, api_key: str | None = None, limit: int | None = None):
    from .groq_client import run_groq
    responder = None
    if cfg.demo:
        from .demo import demo_responder as responder
    return run_groq(cfg, text_frame(cfg), api_key=api_key, limit=limit, responder=responder)


def evaluate(cfg: Config) -> pd.DataFrame:
    lab = survival.load_survival(cfg.cache("survival.csv"))
    res = _evaluate.evaluate(cfg, lab)
    print("\nSaved:", cfg.out_dir / "results.csv", "and figures in", cfg.fig_dir)
    if cfg.demo:
        print("These numbers come from SYNTHETIC data and mock predictions. They are not results.")
    return res


def error_examples(cfg: Config, model: str, n: int = 8) -> pd.DataFrame:
    return _evaluate.error_examples(cfg, model, text_frame(cfg), n)


def status(cfg: Config) -> None:
    """Which stages have been run so far."""
    checks = [("prepare", cfg.cache("master.parquet")), ("snapshot a", cfg.cache("dex_a_pairs.parquet")),
              ("snapshot b", cfg.cache("dex_b_pairs.parquet")), ("survival labels", cfg.cache("survival.csv")),
              ("stage 1", cfg.out_dir / "stage1_summary.csv"), ("website text", cfg.cache("website_text.parquet")),
              ("splits", cfg.cache("splits.csv")), ("results", cfg.out_dir / "results.csv")]
    for name, path in checks:
        print(f"  [{'x' if path.exists() else ' '}] {name}")
    done = sorted(p.stem for p in cfg.preds_dir.glob("*.csv"))
    print("  predictions:", ", ".join(done) if done else "none yet")


def run_demo(root) -> pd.DataFrame:
    """Exercise the shared survival contracts offline on synthetic data."""
    from .demo import write_mock_predictions
    cfg = setup(root, demo=True)
    prepare(cfg)
    pilot(cfg, 60)
    snapshot(cfg, "a")
    snapshot(cfg, "b")
    make_labels(cfg)
    lab = survival.load_survival(cfg.cache("survival.csv"))
    print("Demo KM groups:", ", ".join(survival.kaplan_meier(lab, "chain")))
    print(f"Demo chain log-rank statistic: {survival.logrank(lab, 'chain').test_statistic:.3f}")
    website_text(cfg)
    heldout = split(cfg)
    baseline(cfg)
    write_mock_predictions(cfg, heldout)
    return evaluate(cfg)
