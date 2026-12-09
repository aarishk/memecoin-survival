"""Exploratory duration study: time to a 30-day low-volume spell in observed pools."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from lifelines import KaplanMeierFitter

from .config import Config
from .gecko_pilot import DAY, END, GeckoTerminal, NETWORKS

START = int(pd.Timestamp("2026-06-01", tz="UTC").timestamp())
ENTRY = START + 6 * DAY
THRESHOLD = 100
SPELL = 30
SENSITIVITY_SPELLS = (14, 30, 60)
RECOVERY_DAYS = 30


def measure_pool(volumes: dict[int, float], spell: int = SPELL) -> tuple[str, int | None, bool]:
    """Return eligibility, days from Jun 7, and whether the specified spell was confirmed."""
    if spell < 1:
        raise ValueError("A low-volume spell must have a positive length.")
    days = range(START, END + DAY, DAY)
    if any(d not in volumes for d in days):
        return "incomplete daily history", None, False
    if not any(volumes[d] >= THRESHOLD for d in range(START, ENTRY + DAY, DAY)):
        return "below threshold in entry week", None, False
    consecutive = 0
    for i, d in enumerate(range(ENTRY + DAY, END + DAY, DAY), 1):
        consecutive = consecutive + 1 if volumes[d] < THRESHOLD else 0
        if consecutive == spell:
            return "eligible", i, True
    return "eligible", (END - ENTRY) // DAY, False


def replay_sensitivity(cfg: Config) -> pd.DataFrame:
    """Reapply the predeclared spell lengths without querying or changing the original study."""
    from scipy.stats import binomtest

    from .gecko_pilot import END_DATE, daily_volumes

    frame = pd.read_csv(cfg.cache("pool_duration_rows.csv"))
    rows = []
    for row in frame.itertuples(index=False):
        cache_file = cfg.cache(f"pool_duration_gecko/{END_DATE}_{NETWORKS[row.chain]}_{row.pair_address}.json")
        rec = json.loads(cache_file.read_text())
        if rec["status"] not in (200, 404):
            raise ValueError(f"Unexpected status in cached pool response {cache_file.name}")
        volumes = daily_volumes(rec["body"]) if rec["status"] == 200 else {}
        reason, days, event = measure_pool(volumes)
        if (reason, days, event) != (row.status, None if pd.isna(row.days) else row.days, row.event):
            raise ValueError("Offline replay did not match the original study output.")
        if reason != "eligible":
            continue
        for spell in SENSITIVITY_SPELLS:
            _, day, confirmed = measure_pool(volumes, spell)
            when = ENTRY + day * DAY
            after = [date for date in range(when + DAY, END + DAY, DAY) if volumes[date] >= THRESHOLD]
            rows.append({"chain": row.chain, "pair_address": row.pair_address, "spell_days": spell,
                         "duration_days": day, "event": confirmed, "traded_again": bool(after) and confirmed,
                         "full_recovery_window": confirmed and when + RECOVERY_DAYS * DAY <= END,
                         "traded_again_within_window": bool(after) and (after[0] - when) // DAY <= RECOVERY_DAYS})
    detail = pd.DataFrame(rows)
    if detail.empty:
        raise ValueError("No eligible pools in the original duration study.")
    detail.to_csv(cfg.cache("pool_duration_sensitivity_rows.csv"), index=False)
    report = []
    for spell, group in detail.groupby("spell_days"):
        full = group[group["full_recovery_window"]]
        km = KaplanMeierFitter().fit(group["duration_days"], group["event"])
        # All censoring in this sample is administrative. Use exact endpoint
        # intervals so zero events do not misleadingly imply zero uncertainty.
        events = int(group["event"].sum())
        ci = binomtest(len(group) - events, len(group)).proportion_ci()
        median = km.median_survival_time_
        report.append({"spell_days": spell, "pools": len(group), "events": events,
                       "without_spell_at_end": km.survival_function_.iloc[-1, 0],
                       "without_spell_exact_ci_lo": ci.low, "without_spell_exact_ci_hi": ci.high,
                       "median_confirmation_days": int(median) if np.isfinite(median) else None,
                       "traded_again_by_end": int(group["traded_again"].sum()),
                       "events_with_full_30day_recovery_window": len(full),
                       "traded_again_within_30days": int(full["traded_again_within_window"].sum())})
    result = pd.DataFrame(report)
    output = cfg.out_dir / "stage1"
    result.to_csv(output / "pool_duration_sensitivity.csv", index=False)
    if (output / "pool_duration_curve.csv").is_file():
        plot_sensitivity(output, result)
    print(result.to_string(index=False))
    return result


def plot_sensitivity(output: Path, counts: pd.DataFrame) -> None:
    """One slide figure: the original duration curve and the sensitivity/recovery counts."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    curve = pd.read_csv(output / "pool_duration_curve.csv")
    time, survival, lo, hi = (curve[c].to_numpy() for c in curve.columns)
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4.8), gridspec_kw={"width_ratios": (1.2, 1)})
    left.step(time, survival, where="post", color="#007D91", linewidth=2)
    left.fill_between(time, lo, hi, step="post", color="#007D91", alpha=0.16, label="95% interval")
    left.set(title="Time until a confirmed 30-day spell", xlabel="Days since June 7, 2026",
             ylabel="Share without a confirmed spell", ylim=(0, 1.04), xlim=(0, time[-1]))
    left.yaxis.set_major_formatter(PercentFormatter(1))
    left.legend(loc="lower left", frameon=False, fontsize=9)
    event = counts["events"].to_numpy()
    again = counts["traded_again_by_end"].to_numpy()
    positions = np.arange(len(counts))
    right.barh(positions, again, color="#007D91", label="Later $100+ day observed")
    right.barh(positions, event - again, left=again, color="#B3C6CB", label="No later $100+ day observed")
    for i, n in zip(positions, event):
        right.text(n + 0.2, i, str(n), va="center", fontsize=10)
    right.set(yticks=positions, yticklabels=[f"{d} days" for d in counts["spell_days"]],
              xlabel="Pools with a confirmed spell", xlim=(0, 1 + max(event)), title="Sensitivity to the spell length")
    right.invert_yaxis()
    right.legend(loc="lower right", frameon=False, fontsize=8)
    for ax in (left, right):
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("A sustained drop in trading volume was not always permanent", fontsize=15, weight="bold")
    fig.text(.5, .045, f"{int(counts['pools'].iloc[0])} eligible pools sampled from November listings; "
             "follow-up ended Nov 15. A spell is consecutive days below $100/day.", ha="center", fontsize=9)
    fig.tight_layout(rect=(0, .09, 1, .92))
    fig.savefig(output / "pool_duration_with_sensitivity.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def sample_pools(pairs: pd.DataFrame, seed: int) -> pd.DataFrame:
    """15 equally sampled pools per chain from the pre-existing A/B pool lists."""
    pool = pairs[["chain", "pair_address"]].dropna().copy()
    evm = pool["chain"].ne("solana")
    pool.loc[evm, "pair_address"] = pool.loc[evm, "pair_address"].str.lower()
    pool = pool.drop_duplicates().sort_values(["chain", "pair_address"])
    if set(pool["chain"]) != set(NETWORKS) or pool.groupby("chain").size().min() < 15:
        raise ValueError("The duration study requires at least 15 observed pools per study chain.")
    return (pool.groupby("chain").sample(n=15, random_state=np.random.default_rng(seed))
            .sort_values(["chain", "pair_address"]))


def run(cfg: Config) -> dict:
    """Collect public data and publish counts even when an estimate is not supported."""
    pairs = pd.concat([pd.read_parquet(cfg.cache(f"dex_{tag}_pairs.parquet")) for tag in ("a", "b")])
    pools = sample_pools(pairs, cfg.seed)
    client = GeckoTerminal(cfg.cache("pool_duration_gecko"))
    output = cfg.out_dir / "stage1"
    output.mkdir(exist_ok=True)
    rows = []
    for i, (chain, address) in enumerate(pools.itertuples(index=False, name=None), 1):
        try:
            reason, duration, event = measure_pool(client.pool_volumes(chain, address))
        except (RuntimeError, OSError, KeyError, TypeError, ValueError) as exc:
            # Do not convert provider failures to inactive pools, or keep hitting a
            # failing endpoint. Preserve the cache and let the caller resume.
            raise RuntimeError(f"Stopped after {i - 1} pools; run again to resume.") from exc
        rows.append((chain, address, reason, duration, event))
        if i % 10 == 0:
            print(f"Daily pool history: {i}/{len(pools)} checked.", flush=True)
    frame = pd.DataFrame(rows, columns=["chain", "pair_address", "status", "days", "event"])
    frame.to_csv(cfg.cache("pool_duration_rows.csv"), index=False)
    counts = frame.assign(included=frame["status"].eq("eligible"),
                          incomplete=frame["status"].eq("incomplete daily history"),
                          entry_below=frame["status"].eq("below threshold in entry week")).groupby("chain").agg(
        sampled=("status", "size"), incomplete=("incomplete", "sum"), below_at_entry=("entry_below", "sum"),
        eligible=("included", "sum"), events=("event", "sum"))
    counts.to_csv(output / "pool_duration_coverage.csv")
    print(counts.to_string())
    eligible = frame[frame["status"].eq("eligible")]
    stats = {"window_start_utc": "2026-06-01", "time_origin_utc": "2026-06-07", "end_utc": "2026-11-15",
             "sampled_pools": len(frame), "eligible": len(eligible), "events": int(eligible["event"].sum()),
             "excluded_incomplete": int(counts["incomplete"].sum()),
             "excluded_below_at_entry": int(counts["below_at_entry"].sum()),
             "definition": "First confirmation of 30 consecutive UTC days below USD 100 in the observed pool.",
             "population": "Equal samples by chain from pools observed in Nov snapshots; not all cohort pools.",
             "reported_curve": False, "median_days": None}
    # Conservative reporting floor fixed before collection; no contested subgroup curves.
    if len(eligible) >= 20 and int(eligible["event"].sum()) >= 5:
        km = KaplanMeierFitter(label="Eligible sampled pools").fit(eligible["days"], eligible["event"])
        stats["reported_curve"] = True
        if np.isfinite(km.median_survival_time_):
            stats["median_days"] = int(km.median_survival_time_)
        km.survival_function_.join(km.confidence_interval_).to_csv(output / "pool_duration_curve.csv")
        km.event_table.to_csv(output / "pool_duration_risk_table.csv")
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from lifelines.plotting import add_at_risk_counts
        ax = km.plot_survival_function()
        ax.set(xlabel="Days after June 7, 2026", ylabel="Share without a confirmed 30-day spell",
               title="Trading persistence in eligible sampled pools")
        add_at_risk_counts(km, ax=ax, rows_to_show=["At risk"])
        ax.figure.savefig(output / "pool_duration.png", dpi=180, bbox_inches="tight")
        plt.close(ax.figure)
    (output / "pool_duration_summary.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--cached-sensitivity", action="store_true",
                        help="Replay the existing sample for the 14/30/60-day variants, without API requests.")
    args = parser.parse_args()
    (replay_sensitivity if args.cached_sensitivity else run)(Config(args.root))
