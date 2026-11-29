"""Generate 5 high-DPI, slide-ready presentation charts strictly from verified frozen outputs.

No network calls. Reads existing verified CSV/JSON files and cached Study B logs read-only;
writes PNGs only to memecoin-results/outputs/presentation/charts/.
"""
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

MR = Path("/Users/aarish/Documents/MSCompSci/CMPT983/memecoin-results")
SV = MR / "source-validation"
OUT = MR / "outputs" / "presentation" / "charts"
OUT.mkdir(parents=True, exist_ok=True)

# Cohesive slide palette
NAVY = "#0F172A"
SLATE = "#475569"
MUTED = "#94A3B8"
GRID = "#E2E8F0"
BLUE = "#2563EB"
BLUE_LIGHT = "#93C5FD"
TEAL = "#0D9488"
AMBER = "#D97706"
RED = "#DC2626"
RED_LIGHT = "#F87171"
GREEN = "#059669"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.9,
    "axes.labelcolor": NAVY,
    "xtick.color": SLATE,
    "ytick.color": NAVY,
    "text.color": NAVY,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


def clean_axes(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def chart_01_study_a_models():
    df = pd.read_csv(MR / "amd-review" / "verified-amd" / "outputs" / "model_metrics.csv").set_index("model")
    order = [
        ("indicators", "Indicators only\n(6 Oct features)", BLUE),
        ("indicators_plus_tfidf", "Indicators +\nTF-IDF text", "#64748B"),
        ("finbert", "FinBERT\n(fine-tuned text)", "#64748B"),
        ("indicators_plus_lm", "Indicators + Qwen2.5\n(selected LM)", RED),
        ("qwen_zero", "Qwen2.5 zero-shot\n(text alone)", RED_LIGHT),
    ]
    labels = [x[1] for x in order]
    colors = [x[2] for x in order]
    y = np.arange(len(order))[::-1]

    fig, axes = plt.subplots(1, 2, figsize=(12.2, 5.2), sharey=True)
    specs = [
        ("average_precision", "average_precision_lo", "average_precision_hi",
         "Test Average Precision (AP)", 20 / 448, "Chance (0.045)", 0.62),
        ("roc_auc", "roc_auc_lo", "roc_auc_hi",
         "Test AUROC", 0.50, "Coin flip (0.50)", 1.05),
    ]
    for ax, (col, lo_col, hi_col, title, ref_val, ref_lbl, xmax) in zip(axes, specs):
        vals = np.array([df.loc[k, col] for k, _, _ in order])
        los = np.array([df.loc[k, lo_col] for k, _, _ in order])
        his = np.array([df.loc[k, hi_col] for k, _, _ in order])
        xerr = np.vstack([vals - los, his - vals])

        ax.barh(y, vals, height=0.58, color=colors, alpha=0.90, zorder=3)
        ax.errorbar(vals, y, xerr=xerr, fmt="none", ecolor=NAVY, elinewidth=1.4, capsize=4, zorder=4)
        ax.axvline(ref_val, color=SLATE, ls="--", lw=1.2, zorder=2)
        ax.text(ref_val + 0.012 * xmax, -0.52, ref_lbl, fontsize=9, color=SLATE, va="bottom", ha="left")

        for yi, v, hi in zip(y, vals, his):
            ax.text(hi + 0.018 * xmax, yi, f"{v:.3f}", va="center", ha="left", fontsize=10.5,
                    fontweight="bold" if yi in (4, 1) else "normal", color=NAVY)

        ax.set_xlim(0, xmax)
        ax.set_ylim(-0.7, len(order) - 0.35)
        ax.set_title(title, fontsize=12.5, fontweight="bold", pad=10)
        ax.grid(axis="x", color=GRID, zorder=1)
        clean_axes(ax)

    axes[0].set_yticks(y)
    axes[0].set_yticklabels(labels, fontsize=10.5)
    axes[0].set_xlabel("Higher is better (bars show 95% bootstrap CI)", fontsize=10, color=SLATE)
    axes[1].set_xlabel("Higher is better (bars show 95% bootstrap CI)", fontsize=10, color=SLATE)

    fig.suptitle("Study A: October Market Indicators Outperform LLM Website Scoring",
                 fontsize=14, fontweight="bold", y=0.98)
    fig.text(0.5, 0.915, "Exploratory website holdout: 448 test coins, 20 positive sites (4.46% prevalence), 2,000 paired site-grouped bootstraps",
             ha="center", fontsize=10, color=SLATE)
    fig.tight_layout(rect=(0, 0, 1, 0.89))
    fig.savefig(OUT / "01_study_a_models.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def chart_02_study_b_cohort_and_ts_gate():
    ret = json.loads((SV / "october-returns" / "returns_results.json").read_text())
    ts = json.loads((SV / "tradingstrategy-validation" / "validation_primary.json").read_text())
    r4 = ret["lower"]["R4_non_eligible"]

    fig, axes = plt.subplots(1, 2, figsize=(13.0, 5.2), gridspec_kw={"width_ratios": [1.05, 1.15]})

    # Left panel: 500 sampled Ethereum tokens breakdown
    cats = [
        ("Entry-week active\n(eligible for KM)", 198, BLUE),
        ("Quiet in entry week,\n≥$100 later", r4["followup_100_day_tokens"], TEAL),
        ("Pool exists,\n0 swaps in 2 yrs", r4["pool_zero_swaps"], "#64748B"),
        ("Swaps only\nbelow $100/day", r4["swaps_no_followup_100_day"], AMBER),
        ("No V2/V3 WETH\npool found", r4["no_v2_or_v3_pool"], MUTED),
        ("Excluded\n(V3 300-call cap)", 2, RED),
    ]
    y = np.arange(len(cats))[::-1]
    vals = [c[1] for c in cats]
    cols = [c[2] for c in cats]
    axes[0].barh(y, vals, height=0.62, color=cols, alpha=0.92, zorder=3)
    for yi, v in zip(y, vals):
        pct = v / 500 * 100
        axes[0].text(v + 4, yi, f"{v} ({pct:.1f}%)", va="center", fontsize=10, fontweight="bold" if v == 198 else "normal")
    axes[0].set_yticks(y)
    axes[0].set_yticklabels([c[0] for c in cats], fontsize=9.8)
    axes[0].set_xlim(0, 255)
    axes[0].set_xlabel("Tokens (out of 500 random Ethereum sample)", fontsize=10, color=SLATE)
    axes[0].set_title("A. Random Ethereum Sample (n = 500)", fontsize=12, fontweight="bold", pad=10)
    axes[0].grid(axis="x", color=GRID, zorder=1)
    clean_axes(axes[0])

    # Right panel: Trading Strategy NO-GO gate summary
    gates = [
        (r"G1 · Ever-≥\$100 pools" + "\n" + r"(rule: ≥95%)", ts["G1_any100_present_share"] * 100, 95.0, False, "94.9% (56/59) — FAIL"),
        (r"G2 · Swap days present" + "\n" + r"(rule: ≥99%, 0 ≥\$100 missed)", (1 - ts["G2_missing_share"]) * 100, 99.0, False, r"90.9% (127 ≥\$100 missed) — FAIL"),
        (r"G3 · Days w/o big mismatch" + "\n" + r"(rule: 0 outside \$95–\$105)", 99.75, 100.0, False, r"26 errors up to \$854 vs \$9 — FAIL"),
        ("G4 · Exact swap counts\n(rule: ≥95% exact)", ts["G4_exact_share"] * 100, 95.0, False, "77.7% exact — FAIL"),
        ("G5 · 30-day KM median\n(endpoint trap on busy pools)", 94.4, 90.0, True, "206 vs 206 days — PASS (trap!)"),
    ]
    yg = np.arange(len(gates))[::-1]
    g_vals = [g[1] for g in gates]
    g_cols = [GREEN if g[3] else RED for g in gates]
    axes[1].barh(yg, g_vals, height=0.58, color=g_cols, alpha=0.88, zorder=3)
    for yi, (name, val, thr, passed, note) in zip(yg, gates):
        axes[1].plot([thr, thr], [yi - 0.34, yi + 0.34], color=NAVY, lw=2.2, zorder=4)
        text_x = max(val, thr) + 2.0
        axes[1].text(text_x, yi, note, va="center", fontsize=9.2,
                     fontweight="bold", color=GREEN if passed else RED)
    axes[1].set_yticks(yg)
    axes[1].set_yticklabels([g[0] for g in gates], fontsize=9.4)
    axes[1].set_xlim(65, 156)
    axes[1].set_xticks([70, 80, 90, 100])
    axes[1].set_xticklabels(["70%", "80%", "90%", "100%"])
    axes[1].set_xlabel("Measured accuracy vs. black rule threshold (94 complete V2/WETH pools)", fontsize=9.5, color=SLATE)
    axes[1].set_title("B. Why We Rejected Free Daily Candles (NO-GO)", fontsize=12, fontweight="bold", pad=10)
    axes[1].grid(axis="x", color=GRID, zorder=1)
    clean_axes(axes[1])

    fig.suptitle("Study B Data Validation: Clean Random Sample & Strict Source Gate",
                 fontsize=14, fontweight="bold", y=0.98)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(OUT / "02_study_b_cohort_and_ts_gate.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def chart_03_study_b_km_pooled():
    if str(SV) not in sys.path:
        sys.path.insert(0, str(SV))
    import analyze_october_expansion as ae
    from analyze_october_duration import day_prices
    from analyze_october_venues import token_venues
    from lifelines import KaplanMeierFitter

    def no_net(*a, **k):
        raise RuntimeError("network disabled")

    ae.aod.price_chart = no_net
    ae.HOURLY_BUDGET = 0
    daily, hourly = day_prices(), ae.Hourly()
    s984, s985 = token_venues(), ae.phase3_venues()
    pop = {t: ae.token_data(v, daily, hourly) for t, v in {**s984, **s985}.items() if v["complete"]}

    kms = {}
    for spell in (14, 30, 60):
        res = [r for r in (ae.bounded(t["states"], spell, ae.ORIG) for t in pop.values()) if r and r["status"] == "eligible"]
        km = KaplanMeierFitter().fit([r["duration_days"] for r in res], [r["event"] for r in res])
        kms[spell] = (km, res)

    assert len(kms[30][1]) == 198 and sum(r["event"] for r in kms[30][1]) == 155 and kms[30][0].median_survival_time_ == 259.0

    fig, ax = plt.subplots(figsize=(11.2, 5.8))

    # Plot 14-day and 60-day sensitivity curves
    for spell, label, color, ls in (
        (60, "60-day quiet spell (median: 468 days)", GREEN, "-."),
        (14, "14-day quiet spell (median: 160 days)", "#64748B", "--"),
    ):
        sf = kms[spell][0].survival_function_.iloc[:, 0]
        ax.step(sf.index, sf.values * 100, where="post", color=color, ls=ls, lw=1.8, alpha=0.85, label=label, zorder=2)

    # Plot primary 30-day curve with 95% CI ribbon
    km30 = kms[30][0]
    sf30 = km30.survival_function_.iloc[:, 0]
    ci30 = km30.confidence_interval_
    ax.fill_between(sf30.index, ci30.iloc[:, 0].values * 100, ci30.iloc[:, 1].values * 100,
                    step="post", color=BLUE_LIGHT, alpha=0.35, label="30-day 95% CI", zorder=2)
    ax.step(sf30.index, sf30.values * 100, where="post", color=BLUE, lw=2.8,
            label="30-day quiet spell — primary (median: 259 days)", zorder=4)

    # Median guide lines & callout
    ax.plot([0, 259], [50, 50], color=NAVY, ls=":", lw=1.2, zorder=3)
    ax.plot([259, 259], [0, 50], color=NAVY, ls=":", lw=1.2, zorder=3)
    ax.scatter([259], [50], color=RED, s=55, zorder=5)
    ax.annotate("Median: 259 days (~8.5 mo)\n95% CI: 193–392 days",
                xy=(259, 50), xytext=(305, 76),
                arrowprops=dict(arrowstyle="->", color=NAVY, lw=1.2),
                fontsize=10, fontweight="bold", color=NAVY,
                bbox=dict(boxstyle="round,pad=0.35", fc="#FFF7ED", ec=AMBER, lw=1.1), zorder=6)

    # Key milestone dots on 30-day curve
    milestones = [
        (180, 125 / 198 * 100, "6 mo: 63%", (-72, -16)),
        (365, 90 / 198 * 100, "1 yr: 45%", (18, 18)),
        (762, 43 / 198 * 100, "2 yr: 22% (43/198)", (-135, -36)),
    ]
    for d, pct, txt, offset in milestones:
        ax.scatter([d], [pct], color=BLUE, edgecolor="white", s=55, lw=1.4, zorder=5)
        ax.annotate(txt, xy=(d, pct), xytext=offset, textcoords="offset points",
                    fontsize=9.5, fontweight="bold", color=BLUE,
                    bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.88),
                    arrowprops=dict(arrowstyle="-", color=BLUE, lw=0.9))

    ax.set_xlim(0, 775)
    ax.set_ylim(0, 104)
    ax.set_xticks([0, 90, 180, 270, 365, 540, 730])
    ax.set_xticklabels(["Day 0\nOct '24", "90", "180\n(6 mo)", "270", "365\n(1 yr)", "540", "730\n(2 yr)"], fontsize=9.8)
    ax.set_ylabel("Tokens without a confirmed quiet spell (%)", fontsize=11, fontweight="bold")
    ax.set_xlabel("Follow-up days after Oct 15, 2024 (UTC)", fontsize=10.5, color=SLATE, labelpad=6)
    ax.grid(color=GRID, zorder=1)
    ax.legend(loc="upper right", frameon=True, facecolor="white", edgecolor=GRID, fontsize=9.5)
    clean_axes(ax)

    # Clean at-risk summary bar below x-axis
    at_risk_text = "At risk (30-day primary):   Day 0 = 198   |   Day 90 = 167   |   Day 180 = 125   |   Day 365 = 90   |   Day 540 = 55   |   Day 762 = 43"
    fig.text(0.5, 0.015, at_risk_text, ha="center", fontsize=9.5, family="monospace",
             color=SLATE, bbox=dict(boxstyle="round,pad=0.3", fc="#F8FAFC", ec=GRID))

    fig.suptitle("Study B: Time to First Confirmed Quiet Spell (Pooled n = 198 Active Ethereum Tokens)",
                 fontsize=13.5, fontweight="bold", y=0.98)
    fig.text(0.5, 0.925, "Measured across Uniswap V2+V3 WETH venues only (not coin lifetimes; 43 tokens right-censored at day 762)",
             ha="center", fontsize=9.8, color=SLATE)
    fig.tight_layout(rect=(0, 0.06, 1, 0.90))
    fig.savefig(OUT / "03_study_b_km_pooled.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def chart_04_study_b_daily_active():
    df = pd.read_csv(SV / "october-returns" / "daily_active_share.csv")
    days = df["day"].values
    lo_act = df["active_30_lower"].values * 100
    hi_act = df["active_30_upper"].values * 100
    lo_q = df["qual_lower"].values * 100
    hi_q = df["qual_upper"].values * 100

    fig, ax = plt.subplots(figsize=(11.5, 5.4))
    ax.fill_between(days, lo_act, hi_act, color=BLUE_LIGHT, alpha=0.45, zorder=2)
    ax.plot(days, lo_act, color=BLUE, lw=2.3, label="Active at least once in prior 30 days (lower–upper bounds)", zorder=4)
    ax.fill_between(days, lo_q, hi_q, color="#FDE68A", alpha=0.45, zorder=2)
    ax.plot(days, lo_q, color=AMBER, lw=1.35, alpha=0.92, label="Reached ≥$100 on that single day", zorder=3)

    # Milestone callouts placed in clear open space around the blue curve
    for d, x_off, y_off in ((90, 0, 5.8), (180, 0, -10.5), (365, 0, -11.5), (540, -16, -10.5), (762, -10, -10.5)):
        ax.axvline(d, color=GRID, ls="--", lw=1.0, zorder=1)
        val = lo_act[d - 1]
        ax.scatter([d], [val], color=BLUE, edgecolor="white", s=45, lw=1.2, zorder=5)
        ha = "right" if d in (540, 762) else "center"
        ax.text(d + x_off, val + y_off, f"Day {d}: {val:.0f}%",
                fontsize=9.3, fontweight="bold", color=BLUE, ha=ha,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.88))

    # Single-day cutoff label
    q762 = lo_q[-1]
    ax.scatter([762], [q762], color=AMBER, edgecolor="white", s=45, lw=1.2, zorder=5)
    ax.text(756, q762 - 8.5, f"Day 762 single-day: {q762:.0f}%",
            fontsize=9.3, fontweight="bold", color=AMBER, ha="right",
            bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.85))

    ax.set_xlim(1, 770)
    ax.set_ylim(0, 105)
    ax.set_xticks([1, 90, 180, 270, 365, 540, 730])
    ax.set_xticklabels(["Day 1\nOct '24", "90", "180\n(6 mo)", "270", "365\n(1 yr)", "540", "730\n(2 yr)"], fontsize=9.8)
    ax.set_ylabel("Share of 198 eligible tokens (%)", fontsize=11, fontweight="bold")
    ax.set_xlabel("Follow-up days after Oct 15, 2024 (UTC)", fontsize=10.5, color=SLATE)
    ax.grid(axis="y", color=GRID, zorder=1)
    clean_axes(ax)

    # Legend placed cleanly ABOVE the axes so nothing overlaps!
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=False, fontsize=10)

    fig.suptitle("Study B: Active in Past 30 Days vs. Active on Any Single Day (n = 198 Tokens)",
                 fontsize=13.5, fontweight="bold", y=1.02)
    fig.text(0.5, 0.96, "Large gap shows comebacks are intermittent: 45% traded in the final month, but only 14% qualified on day 762 itself",
             ha="center", fontsize=9.8, color=SLATE)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(OUT / "04_study_b_daily_active.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def chart_05_study_b_returns_blips():
    ret = json.loads((SV / "october-returns" / "returns_results.json").read_text())["lower"]
    r3 = ret["R3_concentration"]
    r2 = ret["R2_persistence"]

    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.1))

    # Left: Single-trade concentration
    groups = [
        ("First return\nday (n=152)", r3["first_return_day"]["pooled_days"]),
        ("All post-spell\nactive days", r3["post_spell_all"]["pooled_days"]),
        ("Pre-spell\n(event tokens)", r3["benchmark_pre_spell_event"]["pooled_days"]),
        ("Never went\nquiet (n=43)", r3["benchmark_censored"]["pooled_days"]),
    ]
    x = np.arange(len(groups))
    w = 0.36
    one = [g[1]["share_one_swap"] * 100 for g in groups]
    top80 = [g[1]["share_top_ge_80pct"] * 100 for g in groups]
    axes[0].bar(x - w / 2, one, w, color=RED, alpha=0.90, label="Exactly 1 swap (%)", zorder=3)
    axes[0].bar(x + w / 2, top80, w, color=BLUE, alpha=0.90, label="Top swap ≥80% of daily WETH (%)", zorder=3)
    for i, (a, b) in enumerate(zip(one, top80)):
        axes[0].text(i - w / 2, a + 1.8, f"{a:.1f}%", ha="center", fontsize=9.3, fontweight="bold", color=RED)
        axes[0].text(i + w / 2, b + 1.8, f"{b:.1f}%", ha="center", fontsize=9.3, fontweight="bold", color=BLUE)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([g[0] for g in groups], fontsize=9.5)
    axes[0].set_ylim(0, 72)
    axes[0].set_ylabel("Share of ≥$100 qualifying days (%)", fontsize=10.5, fontweight="bold")
    axes[0].set_title("A. Post-Spell Days Are Much More Single-Trade Heavy", fontsize=11.5, fontweight="bold", pad=10)
    axes[0].legend(loc="upper right", frameon=True, facecolor="white", edgecolor=GRID, fontsize=9.2)
    axes[0].grid(axis="y", color=GRID, zorder=1)
    clean_axes(axes[0])

    # Right: Distribution of post-confirmation qualifying days
    bk = r2["post_qual_day_buckets_returning"]
    bk_labels = ["0\n(no return)", "1 day", "2–5 days", "6–29 days", "≥30 days"]
    bk_vals = [r2["no_return"], bk["eq_1"], bk["2_to_5"], bk["6_to_29"], bk["ge_30"]]
    bk_cols = [MUTED, RED, AMBER, BLUE_LIGHT, GREEN]
    bars = axes[1].bar(bk_labels, bk_vals, color=bk_cols, alpha=0.92, zorder=3)
    for bar, v in zip(bars, bk_vals):
        axes[1].text(bar.get_x() + bar.get_width() / 2, v + 1.8, str(v), ha="center", fontsize=10.5, fontweight="bold")
    axes[1].set_ylim(0, 96)
    axes[1].set_ylabel("Tokens (out of 155 with first 30-day spell)", fontsize=10.5, fontweight="bold")
    axes[1].set_title("B. Yet Comebacks Recur (Median 16 Active Days)", fontsize=11.5, fontweight="bold", pad=10)
    axes[1].text(0.03, 0.93, "152 / 155 returned · Median 4 episodes\nOnly 3.5% of post-spell days qualify",
                 transform=axes[1].transAxes, va="top", fontsize=9.3, color=NAVY,
                 bbox=dict(boxstyle="round,pad=0.35", fc="#F8FAFC", ec=GRID))
    axes[1].grid(axis="y", color=GRID, zorder=1)
    clean_axes(axes[1])

    fig.suptitle("Study B: Comebacks Are Real Recurring Episodes, Yet Thin & Concentrated",
                 fontsize=13.5, fontweight="bold", y=0.98)
    fig.text(0.5, 0.92, "Uniswap V2+V3 WETH venues (lower bound shown; upper bound differs by ≤0.2 pp; single swap ≠ trader identity)",
             ha="center", fontsize=9.6, color=SLATE)
    fig.tight_layout(rect=(0, 0, 1, 0.89))
    fig.savefig(OUT / "05_study_b_returns_blips.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    chart_01_study_a_models()
    chart_02_study_b_cohort_and_ts_gate()
    chart_03_study_b_km_pooled()
    chart_04_study_b_daily_active()
    chart_05_study_b_returns_blips()
    print("Generated all 5 charts in", OUT)
