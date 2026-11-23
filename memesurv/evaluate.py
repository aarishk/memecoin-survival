"""Metrics, confidence intervals, result tables and figures."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, roc_auc_score, roc_curve

from .config import Config
from .splits import load_splits
from .survival import CATEGORIES, PREDICTION_COLUMNS, PROBABILITY_COLUMNS, c_index, paired_bootstrap

BASELINE = "cox"
MODEL_LABELS = {
    "cox": "Cox (October indicators)",
    "demo_text": "Mock text predictions",
    "finbert": "FinBERT, fine-tuned",
    "fingpt_zero": "FinGPT, zero-shot",
    "finma_zero": "FinMA-7B, zero-shot",
    "qwen_zero": "Open 7B model, zero-shot",
    "qwen_icl": "Open 7B model + in-context examples",
    "qwen_rag": "Open 7B model + RAG",
    "llama70b_zero": "Llama-3.3-70B, zero-shot",
    "ensemble": "Warning signs + best text model",
}
# Chart colours: reference categorical palette, fixed order (blue, orange, aqua, yellow)
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
INK, MUTED, GRID, NEUTRAL = "#0b0b0b", "#52514e", "#e4e3df", "#8a8984"


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def survivors_in_top(y: np.ndarray, s: np.ndarray, frac: float = 0.2) -> float:
    """Share of the actual survivors found in the `frac` of coins with the highest survival score.
    A random model scores `frac` (0.20 for the top 20%)."""
    if y.sum() == 0:
        return float("nan")
    k = max(1, int(round(frac * len(s))))
    best = np.argsort(-s, kind="stable")[:k]
    return float(y[best].sum() / y.sum())


def load_predictions(cfg: Config) -> dict[str, pd.DataFrame]:
    preds = {}
    for p in sorted(cfg.preds_dir.glob("*.csv")):
        d = pd.read_csv(p, dtype={"token_id": str})
        if (not set(PREDICTION_COLUMNS) <= set(d.columns) or d.empty
                or d["token_id"].isna().any() or d["token_id"].duplicated().any()
                or not d["split"].isin(["val", "test"]).all()
                or not pd.api.types.is_bool_dtype(d["parse_ok"])):
            raise ValueError(f"{p.name} is not a PLAN §4 prediction file. Keep legacy files outside predictions/.")
        valid = d.loc[d["parse_ok"]]
        probs = valid[list(PROBABILITY_COLUMNS)].to_numpy(dtype=float)
        scores = valid["score"].to_numpy(dtype=float)
        if not (np.isfinite(scores).all() and ((probs >= 0) & (probs <= 1)).all()
                and np.allclose(probs.sum(axis=1), 1)):
            raise ValueError(f"{p.name} has invalid probabilities or scores on parse_ok rows.")
        preds[p.stem] = d
    return preds


def evaluate(cfg: Config, labels: pd.DataFrame, make_figures: bool = True) -> pd.DataFrame:
    """Score the same valid held-out rows for every model; never tune on the test set."""
    preds = load_predictions(cfg)
    if not preds:
        raise FileNotFoundError(f"No prediction files in {cfg.preds_dir}")
    splits = load_splits(cfg).set_index("token_id")["split"]
    expected = splits.index[splits.eq("test")].sort_values()
    common = expected
    tests = {}
    for name, d in preds.items():
        if not (splits.reindex(d["token_id"]).to_numpy() == d["split"].to_numpy()).all():
            raise ValueError(f"{name} contains a coin outside its declared held-out split.")
        test = d.loc[d["split"].eq("test")].set_index("token_id")
        tests[name] = test
        common = common.intersection(test.index[test["parse_ok"]], sort=False)
    if not len(common):
        raise ValueError("No common test predictions with parse_ok=True.")
    lab = labels.set_index("token_id").reindex(common)
    if lab["time_days"].isna().any() or not lab["category"].isin(CATEGORIES).all():
        raise ValueError("Stage 2 test coins must have observed times and A–D categories.")
    t, e = lab["time_days"].to_numpy(dtype=float), lab["event"].to_numpy(dtype=int)
    y = lab["category"].eq("D").to_numpy(dtype=int)
    scores = {name: test.loc[common, "score"].to_numpy(dtype=float) for name, test in tests.items()}
    boots = paired_bootstrap(t, scores, e, cfg.n_boot, cfg.seed)
    rows, curves = [], {}
    for name, test in tests.items():
        s, bs = scores[name], boots[name]
        probs = test.loc[common, list(PROBABILITY_COLUMNS)].to_numpy(dtype=float)
        category = np.array(CATEGORIES)[probs.argmax(axis=1)]
        ci = np.percentile(bs, [2.5, 97.5]) if len(bs) else (np.nan, np.nan)
        has_two_classes = len(np.unique(y)) == 2
        row = {
            "model": name, "label": MODEL_LABELS.get(name, name),
            "n_test": len(y), "n_expected": len(expected), "n_survivors": int(y.sum()),
            "n_missing": len(expected) - len(test), "n_parse_failed": int((~test["parse_ok"]).sum()),
            "c_index": c_index(t, s, e), "c_index_lo": ci[0], "c_index_hi": ci[1], "n_boot": len(bs),
            "auroc": roc_auc_score(y, probs[:, 3]) if has_two_classes else np.nan,
            "accuracy": accuracy_score(lab["category"], category),
            "macro_f1": f1_score(lab["category"], category, labels=CATEGORIES, average="macro", zero_division=0),
            "survivors_in_top20": survivors_in_top(y, s, 0.2),
        }
        if BASELINE in scores and name != BASELINE:
            diff_ci = np.percentile(bs - boots[BASELINE], [2.5, 97.5]) if len(bs) else (np.nan, np.nan)
            row.update(c_index_minus_baseline=row["c_index"] - c_index(t, scores[BASELINE], e),
                       diff_lo=diff_ci[0], diff_hi=diff_ci[1])
        rows.append(row)
        if has_two_classes:
            curves[name] = roc_curve(y, probs[:, 3])[:2]
        pd.DataFrame(confusion_matrix(lab["category"], category, labels=CATEGORIES), index=CATEGORIES,
                     columns=CATEGORIES).rename_axis("actual").to_csv(cfg.out_dir / f"confusion_{name}.csv")
    res = pd.DataFrame(rows).sort_values("c_index", ascending=False).reset_index(drop=True)
    res.to_csv(cfg.out_dir / "results.csv", index=False)
    shown = ["label", "n_test", "n_expected", "n_parse_failed", "c_index", "c_index_lo", "c_index_hi", "auroc"]
    print(res[shown].to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    if make_figures:
        if res["c_index"].notna().any():
            plot_c_index_bars(cfg, res)
        if curves:
            plot_roc(cfg, res, curves)
    return res


def error_examples(cfg: Config, model: str, df: pd.DataFrame, n: int = 8) -> pd.DataFrame:
    """Most confident mistakes of one model on the test set, for the qualitative slide."""
    d = pd.read_csv(cfg.preds_dir / f"{model}.csv")
    d = d[d["split"] == "test"].merge(df[["token_id", "name", "symbol", "survive", "text"]], on="token_id")
    d["text"] = d["text"].str.slice(0, 400)
    missed = d[d["survive"] == 1].nsmallest(n, "score").assign(kind="survived, model said it would fail")
    false_hope = d[d["survive"] == 0].nlargest(n, "score").assign(kind="failed, model said it would survive")
    out = pd.concat([missed, false_hope])[["kind", "name", "symbol", "score", "survive", "text"]]
    out.to_csv(cfg.out_dir / f"error_examples_{model}.csv", index=False)
    return out


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def _style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0, labelsize=10)
    ax.set_axisbelow(True)


def _finish(cfg: Config, fig, name: str):
    if cfg.demo:        # never let a demo chart be mistaken for a result
        fig.text(0.5, 0.5, "SYNTHETIC DEMO DATA", fontsize=30, color="#d0cfca", alpha=0.6,
                 ha="center", va="center", rotation=20, zorder=0)
    path = cfg.fig_dir / name
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    import matplotlib.pyplot as plt
    plt.close(fig)
    return path


def _wilson(k: np.ndarray, n: np.ndarray, z: float = 1.96):
    p = k / np.maximum(n, 1)
    denom = 1 + z ** 2 / np.maximum(n, 1)
    centre = (p + z ** 2 / (2 * np.maximum(n, 1))) / denom
    half = z * np.sqrt(p * (1 - p) / np.maximum(n, 1) + z ** 2 / (4 * np.maximum(n, 1) ** 2)) / denom
    return centre - half, centre + half


def plot_survival_by_group(cfg: Config, df: pd.DataFrame, by: str, order: list, title: str, fname: str, xlabel: str):
    """Share of active October 2024 coins still alive in November 2026, with 95% intervals."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    g = df.groupby(by, observed=True)["survive"].agg(k="sum", n="size").reindex(order).dropna()
    g = g[g["n"] >= 30]            # groups under 30 coins are too small to chart
    rate = g["k"] / g["n"]
    lo, hi = _wilson(g["k"].values, g["n"].values)
    fig, ax = plt.subplots(figsize=(max(7.2, 1.45 * len(g)), 4.0))
    x = np.arange(len(g))
    ax.bar(x, rate * 100, width=0.62, color=SERIES[0], zorder=2)
    ax.errorbar(x, rate * 100, yerr=[(rate - lo) * 100, (hi - rate) * 100], fmt="none",
                ecolor=INK, elinewidth=1, capsize=3, zorder=3)
    for xi, r, h, n in zip(x, rate, hi, g["n"]):
        ax.text(xi, h * 100 + 0.02 * max(hi) * 100, f"{r:.1%}", ha="center", va="bottom", fontsize=10, color=INK)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{lbl}\n(n={int(n):,})" for lbl, n in zip(g.index, g["n"])], fontsize=9.5)
    ax.set_ylabel("Still alive in Nov 2026 (%)", color=MUTED, fontsize=10)
    ax.set_xlabel(xlabel, color=MUTED, fontsize=10)
    ax.set_ylim(0, max(hi) * 100 * 1.2 + 1e-9)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_title(title, loc="left", fontsize=12.5, color=INK, fontweight="bold", pad=12)
    _style(ax)
    g.assign(survival_rate=rate, ci_low=lo, ci_high=hi).to_csv(cfg.out_dir / fname.replace(".png", ".csv"))
    return _finish(cfg, fig, fname)


def launch_cohort(created: pd.Series) -> pd.Categorical:
    order = ["2020 or earlier", "2021", "2022", "2023", "2024 Jan-Jun", "2024 Jul-Oct"]
    y, mth = created.dt.year, created.dt.month
    lab = np.select([y <= 2020, y == 2021, y == 2022, y == 2023, (y == 2024) & (mth <= 6), y == 2024],
                    order, default="unknown")
    return pd.Categorical(np.where(created.isna(), "unknown", lab), categories=order + ["unknown"])


def plot_stage1(cfg: Config, master: pd.DataFrame, labels: pd.DataFrame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    df = master[master["active_2024"]].merge(labels[["token_id", "survive"]], on="token_id")
    df["cohort"] = launch_cohort(pd.to_datetime(df["created"]))
    order = [c for c in df["cohort"].cat.categories if c != "unknown"]
    plot_survival_by_group(cfg, df, "cohort", order, "Survival to November 2026 by launch date",
                           "survival_by_launch_cohort.png", "When the coin was launched")
    chains = df["chain"].value_counts().index.tolist()
    plot_survival_by_group(cfg, df, "chain", chains, "Survival to November 2026 by blockchain",
                           "survival_by_chain.png", "Blockchain")
    coef_path = cfg.out_dir / "stage1_coefficients.csv"
    if coef_path.exists():
        c = pd.read_csv(coef_path).head(14).iloc[::-1]
        fig, ax = plt.subplots(figsize=(7.2, 4.6))
        colors = [SERIES[0] if v > 0 else SERIES[1] for v in c["coefficient"]]
        ax.barh(c["feature"], c["coefficient"], color=colors, height=0.62, zorder=2)
        ax.axvline(0, color=NEUTRAL, linewidth=1)
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_xlabel("Logistic-regression coefficient (numeric features standardised)", color=MUTED, fontsize=10)
        ax.set_title("Warning signs most linked to survival (blue) or failure (orange)",
                     loc="left", fontsize=12.5, color=INK, fontweight="bold", pad=12)
        _style(ax)
        _finish(cfg, fig, "warning_sign_coefficients.png")


def plot_c_index_bars(cfg: Config, res: pd.DataFrame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    r = res.dropna(subset=["c_index"]).sort_values("c_index")
    fig, ax = plt.subplots(figsize=(7.6, 0.5 * len(r) + 1.6))
    y = np.arange(len(r))
    colors = [NEUTRAL if m == BASELINE else SERIES[0] for m in r["model"]]
    ax.barh(y, r["c_index"], color=colors, height=0.6, zorder=2)
    ax.hlines(y, r["c_index_lo"], r["c_index_hi"], color=INK, linewidth=1, zorder=3)
    for yi, v, hi in zip(y, r["c_index"], r["c_index_hi"].fillna(r["c_index"])):
        ax.text(max(v, hi) + 0.012, yi, f"{v:.3f}", va="center", fontsize=10, color=INK)
    ax.axvline(0.5, color=INK, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(0.5, len(r) - 0.42, "random guess", ha="center", va="bottom", fontsize=9, color=MUTED)
    ax.set_ylim(-0.6, len(r) - 0.05)
    ax.set_yticks(y)
    ax.set_yticklabels(r["label"], fontsize=10, color=INK)
    ax.set_xlim(0, 1.08)
    ax.set_xlabel("C-index on the shared test set (lines: 95% bootstrap interval)", color=MUTED, fontsize=10)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_title("Which model best ranks trading lifetimes?", loc="left", fontsize=12.5,
                 color=INK, fontweight="bold", pad=12)
    _style(ax)
    return _finish(cfg, fig, "c_index_by_model.png")


def plot_roc(cfg: Config, res: pd.DataFrame, curves: dict):
    """ROC curves for the baseline and the three best text models (four lines at most)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    others = [m for m in res["model"] if m != BASELINE and m in curves][:3]
    names = ([BASELINE] if BASELINE in curves else []) + others
    fig, ax = plt.subplots(figsize=(5.6, 5.2))
    ax.plot([0, 1], [0, 1], color=NEUTRAL, linewidth=1, linestyle=(0, (4, 3)))
    for i, m in enumerate(names):
        fpr, tpr = curves[m]
        auc = float(res.loc[res["model"] == m, "auroc"].iloc[0])
        ax.plot(fpr, tpr, color=SERIES[i], linewidth=2, label=f"{MODEL_LABELS.get(m, m)} ({auc:.2f})")
    ax.set_xlabel("False positive rate", color=MUTED, fontsize=10)
    ax.set_ylabel("True positive rate", color=MUTED, fontsize=10)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.legend(frameon=False, fontsize=9, loc="lower right", labelcolor=INK)
    ax.set_title("ROC curves on the test set (AUROC in brackets)", loc="left", fontsize=12.5,
                 color=INK, fontweight="bold", pad=12)
    ax.set_aspect("equal")
    _style(ax)
    return _finish(cfg, fig, "roc_curves.png")
