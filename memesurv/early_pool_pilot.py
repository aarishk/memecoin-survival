"""Keyless duration pilot with pool addresses derived without November listings."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from lifelines import KaplanMeierFitter

from .config import Config
from .gecko_pilot import DAY, GeckoTerminal
from .pool_duration import ENTRY, START, THRESHOLD, measure_pool

FACTORY = "0x5c69bee701ef814a2b6a3edd4b1652cb9cc5aa6f"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
INIT_CODE_HASH = bytes.fromhex("96e8ac4277198ff8b6f785478aa9a39f403cb768dd02cbee326c3e7da348845f")
ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
SAMPLE = 100


def uniswap_v2_pair(first: str, second: str = WETH) -> str:
    """Ethereum mainnet Uniswap V2 CREATE2 calculation; existence is not inferred."""
    from Crypto.Hash import keccak

    if any(not ADDRESS.fullmatch(a) or int(a, 16) == 0 for a in (first, second)) or first.lower() == second.lower():
        raise ValueError("Expected two distinct nonzero Ethereum token addresses.")
    a, b = sorted(bytes.fromhex(s[2:]) for s in (first, second))
    salt = keccak.new(digest_bits=256, data=a + b).digest()
    data = b"\xff" + bytes.fromhex(FACTORY[2:]) + salt + INIT_CODE_HASH
    return "0x" + keccak.new(digest_bits=256, data=data).digest()[-20:].hex()


def sample_potential_pools(master: pd.DataFrame, seed: int) -> tuple[pd.DataFrame, int]:
    """Sample October market-file ETH tokens; derive WETH pair IDs without later data."""
    cohort = master.loc[master["active_2024"] & master["chain"].eq("ethereum"), ["token_id", "match_address"]].copy()
    allowed = cohort["match_address"].str.fullmatch(ADDRESS).fillna(False)
    frame = cohort.loc[allowed].copy()
    frame["match_address"] = frame["match_address"].str.lower()
    frame = frame.loc[~frame["match_address"].isin([WETH, "0x" + "0" * 40])]
    if frame["match_address"].duplicated().any():
        raise ValueError("The Ethereum cohort contains duplicate contract addresses.")
    sample = frame.sort_values("token_id").sample(SAMPLE, random_state=seed).copy()
    sample["pair_address"] = sample["match_address"].map(uniswap_v2_pair)
    return sample, len(frame)


def run(cfg: Config, master_path: Path, client=None) -> dict:
    master = pd.read_parquet(master_path, columns=["active_2024", "chain", "token_id", "match_address"])
    sample, n_frame = sample_potential_pools(master, cfg.seed)
    if client is None:
        client = GeckoTerminal(cfg.cache("early_uniswap_gecko"))
    rows = []
    for i, row in enumerate(sample.itertuples(index=False), 1):
        volumes = client.pool_volumes("ethereum", row.pair_address)
        june_activity = any(volumes.get(day, -1) >= THRESHOLD for day in range(START, ENTRY + DAY, DAY))
        reason, duration, event = measure_pool(volumes)
        rows.append({"token_id": row.token_id, "pair_address": row.pair_address, "any_history": bool(volumes),
                     "june_activity_observed": june_activity, "status": reason, "days": duration, "event": event})
        if i % 20 == 0:
            print(f"Pre-June independent-pool pilot: {i}/{len(sample)} checked.", flush=True)
    detail = pd.DataFrame(rows)
    detail.to_csv(cfg.cache("early_uniswap_pilot_rows.csv"), index=False)
    included = detail[detail["status"].eq("eligible")]
    stats = {"population": "Potential Ethereum Uniswap V2 WETH pools from the October market-file token cohort",
             "frame_tokens": n_frame, "sampled": len(detail), "seed": cfg.seed,
             "any_history": int(detail["any_history"].sum()),
             "june_entry_activity_observed": int(detail["june_activity_observed"].sum()),
             "eligible": len(included), "events": int(included["event"].sum()),
             "exclusion_counts": detail["status"].value_counts().drop("eligible", errors="ignore").to_dict(),
             "curve_reported": False, "median_days": None}
    stage1 = cfg.out_dir / "stage1"
    stage1.mkdir(exist_ok=True)
    if len(included) >= 20 and stats["events"] >= 5:
        curve = KaplanMeierFitter(label="Eligible independent Uniswap V2 pools").fit(included["days"], included["event"])
        curve.survival_function_.join(curve.confidence_interval_).to_csv(stage1 / "early_uniswap_persistence.csv")
        stats["curve_reported"] = True
        if np.isfinite(curve.median_survival_time_):
            stats["median_days"] = int(curve.median_survival_time_)
    (stage1 / "early_uniswap_pilot.json").write_text(json.dumps(stats, indent=2) + "\n")
    print(json.dumps(stats, indent=2))
    return stats


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--master", type=Path, required=True)
    args = p.parse_args()
    run(Config(args.root), args.master)
