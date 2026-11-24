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


def measure_pool(volumes: dict[int, float]) -> tuple[str, int | None, bool]:
    """Return eligibility, days from Jun 7, and whether a 30-day spell was confirmed."""
    days = range(START, END + DAY, DAY)
    if any(d not in volumes for d in days):
        return "incomplete daily history", None, False
    if not any(volumes[d] >= THRESHOLD for d in range(START, ENTRY + DAY, DAY)):
        return "below threshold in entry week", None, False
    consecutive = 0
    for i, d in enumerate(range(ENTRY + DAY, END + DAY, DAY), 1):
        consecutive = consecutive + 1 if volumes[d] < THRESHOLD else 0
        if consecutive == SPELL:
            return "eligible", i, True
    return "eligible", (END - ENTRY) // DAY, False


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
    args = parser.parse_args()
    run(Config(args.root))
