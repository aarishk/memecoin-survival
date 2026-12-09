"""Keyless 100-coin GeckoTerminal coverage pilot, not a survival label writer."""
from __future__ import annotations

import argparse
import json
import math
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from .config import EVM_CHAINS, SNAPSHOT_DATE, Config
from .data import load_master
from .labels import summarise_snapshot
from .survival import END_DATE

NETWORKS = {"base": "base", "bsc": "bsc", "ethereum": "eth", "solana": "solana"}
API = "https://api.geckoterminal.com/api/v2"
DAY = 86_400
ENTRY = int(pd.Timestamp(SNAPSHOT_DATE, tz="UTC").timestamp())
END = int(pd.Timestamp(END_DATE, tz="UTC").timestamp())
SNAPSHOT_TZ = "America/Vancouver"


def snapshot_window(path: Path, cohort: pd.DataFrame) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Check that every cohort token was requested in a recorded batch."""
    expected = set(cohort[["chain", "match_address"]].itertuples(index=False, name=None))
    seen, times = set(), []
    with path.open() as stream:
        for line in stream:
            batch = json.loads(line)
            if batch["kind"] == "batch":
                seen.update((batch["chain"], address) for address in batch["addresses"])
            times.append(batch["time"])
    if seen != expected or not times:
        raise ValueError(f"{path.name}: {len(expected - seen)} cohort coins not recorded, "
                         f"{len(seen - expected)} unexpected. Verify the snapshot before using it.")
    return pd.to_datetime(min(times), unit="s", utc=True), pd.to_datetime(max(times), unit="s", utc=True)


def sample_cohort(cohort: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """Draw 25 random coins per study chain, regardless of snapshot or website status."""
    if set(cohort["chain"]) != set(NETWORKS) or cohort.groupby("chain").size().min() < 25:
        raise ValueError("The 100-coin pilot requires at least 25 cohort coins on each of the four chains.")
    if cohort["token_id"].duplicated().any():
        raise ValueError("The pilot requires unique cohort token IDs.")
    rng = np.random.default_rng(seed)
    return (cohort.sort_values("token_id").groupby("chain", sort=True)
            .sample(n=25, random_state=rng).sort_values("token_id"))


def daily_volumes(body: dict) -> dict[int, float]:
    """Read USD volumes on UTC days; missing or duplicate candles are not zeroes."""
    candles = body["data"]["attributes"]["ohlcv_list"]
    if not isinstance(candles, list):
        raise ValueError("Expected a GeckoTerminal candle list.")
    days = {}
    for day, _open, _high, _low, _close, volume in candles:
        if type(day) is not int or day % DAY or not math.isfinite(volume) or volume < 0 or day in days:
            raise ValueError("Invalid or duplicate daily GeckoTerminal candle.")
        days[day] = float(volume)
    return {day: volume for day, volume in days.items() if ENTRY < day <= END}


class GeckoTerminal:
    """A small keyless client; only completed or not-found responses become cache hits."""

    def __init__(self, cache: Path, session=None):
        self.cache = cache
        self.cache.mkdir(parents=True, exist_ok=True)
        self.session = session if session is not None else requests.Session()
        self.next_request = 0.0
        self.requests = 0
        self.cache_hits = 0

    def pool_volumes(self, chain: str, pool: str) -> dict[int, float]:
        network = NETWORKS[chain]
        if not pool.isascii() or not pool.isalnum():
            raise ValueError("Invalid pool address in the snapshot cache.")
        pool = pool.lower() if chain in EVM_CHAINS else pool
        path = self.cache / f"{END_DATE}_{network}_{pool}.json"
        if path.is_file():
            self.cache_hits += 1
            rec = json.loads(path.read_text())
            return daily_volumes(rec["body"]) if rec["status"] == 200 else {}

        url = f"{API}/networks/{network}/pools/{pool}/ohlcv/day"
        params = {"currency": "usd", "aggregate": 1, "before_timestamp": END + DAY - 1,
                  "limit": 1000, "include_empty_intervals": "true"}
        for attempt in range(3):
            time.sleep(max(0.0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + 8.0  # public docs: approximately 10 calls/minute
            self.requests += 1
            try:
                response = self.session.get(url, params=params, timeout=30, allow_redirects=False,
                                            headers={"Accept": "application/json;version=20230203"})
            except (requests.ConnectionError, requests.Timeout):
                if attempt == 2:
                    raise
                continue
            status = response.status_code
            if status in (200, 404):
                body = response.json() if status == 200 else None
                volumes = daily_volumes(body) if status == 200 else {}
                pending = path.with_suffix(".tmp")
                pending.write_text(json.dumps({"status": status, "body": body}))
                pending.replace(path)
                return volumes
            if (status == 429 or 500 <= status < 600) and attempt < 2:
                retry = response.headers.get("Retry-After", "")
                pause = int(retry) if retry.isdecimal() else 8 * (attempt + 1)
                self.next_request = max(self.next_request, time.monotonic() + pause)
                continue
            raise RuntimeError(f"GeckoTerminal returned HTTP {status} for {network}/{pool}. "
                               "Pilot stopped; re-run to resume from the cached responses.")


def known_pool_evidence(pools: list[dict[int, float]], threshold: float) -> tuple[int | None, bool]:
    """Return latest observed qualifying day and whether these pools cover that day through END."""
    daily: Counter = Counter()
    for pool in pools:
        daily.update(pool)
    latest = max((day for day, usd in daily.items() if usd >= threshold), default=None)
    complete = latest is not None and all(
        day in pool for pool in pools for day in range(latest, END + DAY, DAY))
    return latest, complete


def run_pilot(cfg: Config) -> pd.DataFrame:
    """Verify A/B, sample 100 coins, and write diagnostic coverage without changing labels or splits."""
    if cfg.demo:
        raise ValueError("The live GeckoTerminal pilot must not run on demo data.")
    master = load_master(cfg)
    cohort = master.loc[master["active_2024"], ["token_id", "chain", "match_address"]]
    windows = {tag: snapshot_window(cfg.cache(f"dex_{tag}.jsonl"), cohort) for tag in ("a", "b")}
    for tag, (first, last) in windows.items():
        print(f"Snapshot {tag.upper()} journal: {len(cohort):,} cohort addresses; {first} to {last} (UTC).")
        print(f"  Local dates ({SNAPSHOT_TZ}): {first.tz_convert(SNAPSHOT_TZ).date()} "
              f"to {last.tz_convert(SNAPSHOT_TZ).date()}.")
    a_first, a_last = windows["a"]
    if not a_first.tz_convert(SNAPSHOT_TZ).date() <= pd.Timestamp(END_DATE).date() <= a_last.tz_convert(SNAPSHOT_TZ).date():
        raise ValueError(f"Snapshot A journal does not include {END_DATE} in {SNAPSHOT_TZ}. "
                         "Verify its date before the pilot.")
    if a_last >= windows["b"][0]:
        raise ValueError("Snapshot B's recorded collection must start after snapshot A ended.")

    sample = sample_cohort(cohort, cfg.seed)
    pairs = [pd.read_parquet(cfg.cache(f"dex_{tag}_pairs.parquet")) for tag in ("a", "b")]
    alive = [summarise_snapshot(sample, frame, cfg.vol_threshold, cfg.liq_threshold).set_index("token_id")["alive"]
             for frame in pairs]
    pair_keys = ["chain", "match_address", "pair_address"]
    seen_pools = pd.concat([frame[pair_keys] for frame in pairs], ignore_index=True).dropna()
    evm = seen_pools["chain"].isin(EVM_CHAINS)
    seen_pools.loc[evm, "pair_address"] = seen_pools.loc[evm, "pair_address"].str.lower()
    pool_sets = (seen_pools.drop_duplicates().sort_values("pair_address")
                 .groupby(["chain", "match_address"])["pair_address"].agg(list))

    client = GeckoTerminal(cfg.cache("gecko_pilot"))
    rows = []
    for i, row in enumerate(sample.itertuples(index=False), 1):
        confirmed = bool(alive[0][row.token_id] and alive[1][row.token_id])
        eligible = pool_sets.get((row.chain, row.match_address), [])
        history = [] if confirmed else [client.pool_volumes(row.chain, address) for address in eligible]
        day, complete = known_pool_evidence(history, cfg.vol_threshold)
        rows.append({"token_id": row.token_id, "chain": row.chain, "confirmed_alive": confirmed,
                     "not_confirmed_alive": not confirmed,
                     "with_snapshot_pools": bool(eligible) and not confirmed,
                     "with_history": any(history), "with_qualifying_day": day is not None,
                     "last_observed_qualifying_day": pd.to_datetime(day, unit="s", utc=True).date().isoformat()
                     if day is not None else None, "known_pool_candidates": complete})
        if i % 25 == 0:
            print(f"GeckoTerminal pilot: {i}/100 sample coins checked.")

    detail = pd.DataFrame(rows)
    detail.to_csv(cfg.out_dir / "gecko_pilot_coins.csv", index=False)
    coverage = detail.groupby("chain").agg(sampled=("token_id", "size"))
    flags = ["confirmed_alive", "not_confirmed_alive", "with_snapshot_pools", "with_history",
             "with_qualifying_day", "known_pool_candidates"]
    coverage = coverage.join(detail.groupby("chain")[flags].sum())
    coverage["known_pool_candidate_rate"] = coverage["known_pool_candidates"].div(
        coverage["not_confirmed_alive"].replace(0, np.nan))
    coverage.to_csv(cfg.out_dir / "gecko_pilot_by_chain.csv")
    print(coverage.to_string(float_format=lambda value: f"{value:.1%}"))
    print(f"GeckoTerminal keyless requests this run: {client.requests}; cache hits: {client.cache_hits}.")
    print(f"Candle window: UTC calendar days after {SNAPSHOT_DATE} through {END_DATE}, inclusive at the end.")
    print("Candidate days refer only to observed snapshot pools, not verified coin-wide stop dates. "
          "Do not extrapolate the equally sized chain samples as an unweighted cohort rate.")
    return coverage


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Mounted project_data directory")
    args = parser.parse_args()
    if not (args.root / "cache" / "master.parquet").is_file():
        parser.error("--root must point to the shared project_data directory with its existing cache.")
    run_pilot(Config(root=args.root))
