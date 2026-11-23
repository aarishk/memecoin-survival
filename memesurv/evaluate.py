"""Metrics, confidence intervals, result tables and figures."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score, roc_curve

from .config import Config

BASELINE = "warning_signs"
MODEL_LABELS = {
    "warning_signs": "Warning signs (logistic regression)",
    "warning_signs_gbm": "Warning signs (gradient boosting)",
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
def best_threshold(y: np.ndarray, s: np.ndarray) -> float:
    """Score cut-off that maximises macro-F1 (chosen on validation data only)."""
    cands = np.unique(np.quantile(s, np.linspace(0.02, 0.98, 49)))
    f1s = [f1_score(y, (s >= c).astype(int), average="macro", zero_division=0) for c in cands]
    return float(cands[int(np.argmax(f1s))])


def survivors_in_top(y: np.ndarray, s: np.ndarray, frac: float = 0.2) -> float:
    """Share of the actual survivors found in the `frac` of coins with the highest survival score.
    A random model scores `frac` (0.20 for the top 20%)."""
    if y.sum() == 0:
        return float("nan")
    k = max(1, int(round(frac * len(s))))
    best = np.argsort(-s, kind="stable")[:k]
    return float(y[best].sum() / y.sum())


def bootstrap(y: np.ndarray, scores: dict[str, np.ndarray], n_boot: int, seed: int) -> dict[str, np.ndarray]:
    """AUROC for each score vector over the same resamples (so differences are paired)."""
    rng = np.random.default_rng(seed)
    out = {k: [] for k in scores}
    n = len(y)
    while len(next(iter(out.values()))) < n_boot:
        idx = rng.integers(0, n, n)
        if y[idx].min() == y[idx].max():
            continue
        for k, s in scores.items():
            out[k].append(roc_auc_score(y[idx], s[idx]))
    return {k: np.asarray(v) for k, v in out.items()}


def load_predictions(cfg: Config) -> dict[str, pd.DataFrame]:
    preds = {}
    for p in sorted(cfg.preds_dir.glob("*.csv")):
        d = pd.read_csv(p)
        if {"token_id", "split", "score"} <= set(d.columns) and len(d):
            preds[p.stem] = d.dropna(subset=["score"])
    return preds


def make_ensemble(cfg: Config, labels: pd.DataFrame) -> str | None:
    """Average the rank of the baseline and the text model with the best VALIDATION AUROC."""
    preds = load_predictions(cfg)
    if BASELINE not in preds:
        return None
    lab = labels.set_index("token_id")["survive"]
    best, best_auc = None, -1.0
    for name, d in preds.items():
        if name.startswith("warning_signs") or name == "ensemble":
            continue
        v = d[d["split"] == "val"]
        if len(v) < 30 or lab.reindex(v["token_id"]).nunique() < 2:
            continue
        auc = roc_auc_score(lab.reindex(v["token_id"]).values, v["score"].values)
        if auc > best_auc:
            best, best_auc = name, auc
    if best is None:
        return None
    m = preds[BASELINE].merge(preds[best], on=["token_id", "split"], suffixes=("_a", "_b"))
    m["score"] = (m.groupby("split")["score_a"].rank(pct=True) + m.groupby("split")["score_b"].rank(pct=True)) / 2
    m[["token_id", "split", "score"]].to_csv(cfg.preds_dir / "ensemble.csv", index=False)
    print(f"Ensemble = warning signs + {best} (best validation AUROC {best_auc:.3f}).")
    return best


def evaluate(cfg: Config, labels: pd.DataFrame, make_figures: bool = True) -> pd.DataFrame:
    """Score every predictions/*.csv on the test set. Writes outputs/results.csv and figures."""
    preds = load_predictions(cfg)
    if not preds:
        raise FileNotFoundError(f"No prediction files in {cfg.preds_dir}")
    lab = labels.set_index("token_id")["survive"]
    rows, curves, boots = [], {}, {}
    base_test = preds.get(BASELINE)
    base_test = base_test[base_test["split"] == "test"].set_index("token_id")["score"] if base_test is not None else None

    for name, d in preds.items():
        test = d[d["split"] == "test"]
        val = d[d["split"] == "val"]
        y = lab.reindex(test["token_id"]).values.astype(int)
        s = test["score"].values.astype(float)
        if len(y) < 20 or y.min() == y.max():
            print(f"Skipping {name}: not enough test coins of both classes ({len(y)}).")
            continue
        if len(val) >= 30 and lab.reindex(val["token_id"]).nunique() == 2:
            thr = best_threshold(lab.reindex(val["token_id"]).values.astype(int), val["score"].values)
            thr_src = "validation"
        else:
            thr, thr_src = float(np.median(s)), "test median (no validation scores)"
        scores = {"m": s}
        if base_test is not None and name != BASELINE:
            scores["b"] = base_test.reindex(test["token_id"]).values.astype(float)
            if np.isnan(scores["b"]).any():
                scores.pop("b")
        bs = bootstrap(y, scores, cfg.n_boot, cfg.seed)
        row = {
            "model": name, "label": MODEL_LABELS.get(name, name),
            "n_test": len(y), "n_survivors": int(y.sum()),
            "auroc": roc_auc_score(y, s),
            "auroc_lo": np.percentile(bs["m"], 2.5), "auroc_hi": np.percentile(bs["m"], 97.5),
            "avg_precision": average_precision_score(y, s),
            "macro_f1": f1_score(y, (s >= thr).astype(int), average="macro", zero_division=0),
            "survivors_in_top20": survivors_in_top(y, s, 0.2),
            "threshold": thr, "threshold_from": thr_src,
        }
        if "b" in bs:
            diff = bs["m"] - bs["b"]
            row.update({"auroc_minus_baseline": row["auroc"] - roc_auc_score(y, scores["b"]),
                        "diff_lo": np.percentile(diff, 2.5), "diff_hi": np.percentile(diff, 97.5),
                        "share_boot_above_baseline": float((diff > 0).mean())})
        rows.append(row)
        curves[name] = roc_curve(y, s)[:2]
        boots[name] = bs["m"]

    res = pd.DataFrame(rows).sort_values("auroc", ascending=False).reset_index(drop=True)
    res.to_csv(cfg.out_dir / "results.csv", index=False)
    show = res[["label", "n_test", "auroc", "auroc_lo", "auroc_hi", "avg_precision",
                "survivors_in_top20"] + (["auroc_minus_baseline", "diff_lo", "diff_hi"]
                                              if "auroc_minus_baseline" in res else [])]
    base_rate = res["n_survivors"].iloc[0] / res["n_test"].iloc[0]
    print(f"\nTest-set results (survival rate {base_rate:.1%}; a random model has AUROC 0.50, "
          f"average precision {base_rate:.2f}, survivors in top 20% 0.20):")
    print(show.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    if make_figures:
        plot_auroc_bars(cfg, res)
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


def plot_auroc_bars(cfg: Config, res: pd.DataFrame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    r = res.sort_values("auroc")
    fig, ax = plt.subplots(figsize=(7.6, 0.5 * len(r) + 1.6))
    y = np.arange(len(r))
    colors = [NEUTRAL if m.startswith("warning_signs") else SERIES[0] for m in r["model"]]
    ax.barh(y, r["auroc"], color=colors, height=0.6, zorder=2)
    ax.errorbar(r["auroc"], y, xerr=[r["auroc"] - r["auroc_lo"], r["auroc_hi"] - r["auroc"]],
                fmt="none", ecolor=INK, elinewidth=1, capsize=3, zorder=3)
    for yi, v, hi in zip(y, r["auroc"], r["auroc_hi"]):
        ax.text(hi + 0.012, yi, f"{v:.3f}", va="center", fontsize=10, color=INK)
    ax.axvline(0.5, color=INK, linewidth=1, linestyle=(0, (4, 3)))
    ax.text(0.5, len(r) - 0.42, "random guess", ha="center", va="bottom", fontsize=9, color=MUTED)
    ax.set_ylim(-0.6, len(r) - 0.05)
    ax.set_yticks(y)
    ax.set_yticklabels(r["label"], fontsize=10, color=INK)
    ax.set_xlim(min(0.3, r["auroc_lo"].min() - 0.03), min(1.08, r["auroc_hi"].max() + 0.1))
    ax.set_xlabel("AUROC on the shared test set (bars: 95% bootstrap interval)", color=MUTED, fontsize=10)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_title("Which model best predicts two-year survival?", loc="left", fontsize=12.5,
                 color=INK, fontweight="bold", pad=12)
    _style(ax)
    return _finish(cfg, fig, "auroc_by_model.png")


def plot_roc(cfg: Config, res: pd.DataFrame, curves: dict):
    """ROC curves for the baseline and the three best text models (four lines at most)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    others = [m for m in res["model"] if not m.startswith("warning_signs") and m != "ensemble"][:3]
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
