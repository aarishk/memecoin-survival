"""Bounded Ethereum Uniswap V2/WETH October-landmark data collection."""
import csv
import gzip
import json
import re

import pandas as pd

from controls import V2_SWAP, epoch, etherscan, log_block, quote_amount
from discover import CACHE, EVMS, HERE
from ethereum_venue import factory_pair

OUT = HERE / "october-duration"
START = epoch("2024-10-08")
ENTRY = epoch("2024-10-15")
END = epoch("2026-11-16")
DAY = 86400
PAGE_LIMIT = 1000
TOTAL_CALLS = 1200
POOL_CALLS = 65


def write(path, data):
    if path.exists():
        raise FileExistsError(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(temporary, "wt", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
        f.write("\n")
    temporary.replace(path)


def read(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def fixed_sample():
    early = {r["token_id"].lower() for r in csv.DictReader(
        (CACHE / "early_uniswap_pilot_rows.csv").read_text().splitlines())}
    seen = {r["token_id"].lower() for r in read(HERE / "ethereum_venue_paginated.json")["rows"]}
    pools = {r["pair_address"].lower() for r in csv.DictReader(
        (CACHE / "pool_duration_rows.csv").read_text().splitlines()) if r["chain"] == "ethereum"}
    gecko = set()
    for path in (CACHE / "pool_duration_gecko").glob("2026-11-15_eth_*.json"):
        if path.stem.split("_")[-1].lower() not in pools:
            continue
        for token in (read(path).get("body") or {}).get("meta", {}).values():
            if isinstance(token, dict) and token.get("address"):
                gecko.add("ethereum:" + token["address"].lower())
    for tag in ("a", "b"):
        listed = pd.read_parquet(CACHE / f"dex_{tag}_pairs.parquet", columns=["chain", "match_address", "pair_address"])
        selected = listed.loc[listed.chain.eq("ethereum") & listed.pair_address.str.lower().isin(pools)]
        gecko.update("ethereum:" + a.lower() for a in selected.match_address)
    _, weth = EVMS["ethereum"]
    cohort = pd.read_parquet(CACHE / "labels.parquet", columns=["token_id", "chain"])
    ids = cohort.loc[cohort.chain.eq("ethereum"), "token_id"].str.lower()
    ids = ids[ids.str.fullmatch(r"ethereum:0x[0-9a-f]{40}") & ~ids.isin(
        {"ethereum:" + weth, "ethereum:0x" + "0"*40})]
    assert ids.is_unique and len(seen) == 15 and len(early) == 100
    excluded = ids.isin(early | seen | gecko)
    sample = ids[~excluded].sort_values().sample(100, random_state=984).tolist()
    return {"n_frame": len(ids), "n_prior_excluded": int(excluded.sum()), "seed": 984,
            "start_inclusive_utc": "2024-10-08", "landmark_utc": "2024-10-15",
            "end_exclusive_utc": "2026-11-16", "threshold_usd": 100, "spell_days": 30,
            "eligible_floor": 20, "event_floor": 5, "token_ids": sample}


class StopCollection(RuntimeError):
    pass


def block_scan(get, pair, lo, hi):
    """Complete nonoverlapping leaf ranges; check all truncated results against them."""
    ranges, swaps, seen = [], [], set()
    address = pair["pool"]
    lo = max(lo, pair["creation_block"])
    if lo > hi:
        return [], []

    def collect(a, b):
        if len(ranges) >= POOL_CALLS:
            raise ValueError("pool_request_cap")
        status, batch = get({"module": "logs", "action": "getLogs", "address": address,
                             "topic0": V2_SWAP, "fromBlock": a, "toBlock": b,
                             "page": 1, "offset": PAGE_LIMIT})
        if status == "ok" and not isinstance(batch, list):
            raise ValueError("bad_response")
        ranges.append([a, b, status, len(batch or [])])
        if status not in ("ok", "range_timeout"):
            raise ValueError(status)
        keys, rows = set(), []
        for log in batch or []:
            block, stamp = int(log["blockNumber"], 16), int(log["timeStamp"], 16)
            tx, idx = log["transactionHash"].lower(), int(log["logIndex"], 16)
            key = (tx, idx)
            if (not a <= block <= b or not START <= stamp < END or idx < 0
                    or not re.fullmatch(r"0x[0-9a-f]{64}", tx)
                    or log["address"].lower() != address.lower()
                    or log["topics"][0].lower() != V2_SWAP or log.get("removed") is True or key in keys):
                raise ValueError("range_or_identity_mismatch")
            keys.add(key)
            rows.append([block, stamp, tx, idx, str(quote_amount(log, pair["weth_side"]))])
        if status == "range_timeout" or len(rows) == PAGE_LIMIT:
            if a == b:
                raise ValueError("single_block_cap_or_timeout")
            mid = (a+b)//2
            result = collect(a, mid) | collect(mid+1, b)
            if not keys.issubset(result):
                raise ValueError("split_dropped_logs")
            return result
        if len(rows) > PAGE_LIMIT or not seen.isdisjoint(keys):
            raise ValueError("range_or_identity_mismatch")
        seen.update(keys)
        swaps.extend(rows)
        return keys

    collect(lo, hi)
    return swaps, ranges


def verify_capped_page(get, pair, low, high):
    status, first = get({"module": "logs", "action": "getLogs", "address": pair["pool"],
                         "topic0": V2_SWAP, "fromBlock": low, "toBlock": high,
                         "page": 1, "offset": PAGE_LIMIT})
    if status != "ok" or not isinstance(first, list) or len(first) != PAGE_LIMIT:
        raise ValueError("expected_a_capped_control_page")
    blocks = [int(row["blockNumber"], 16) for row in first]
    swaps, ranges = block_scan(get, pair, min(blocks), max(blocks))
    expected = {(row["transactionHash"].lower(), int(row["logIndex"], 16)) for row in first}
    if len(expected) != PAGE_LIMIT or not expected.issubset({(row[2], row[3]) for row in swaps}) or len(ranges) <= 1:
        raise ValueError("capped_control_replay_mismatch")
    return {"pool": pair, "scope": "Only the block span of the first capped page",
            "from_block": min(blocks), "to_block": max(blocks), "ranges": ranges, "swaps": swaps}


def main():
    OUT.mkdir(exist_ok=True)
    cache = OUT / "logs"
    cache.mkdir(exist_ok=True)
    design = fixed_sample()
    if (OUT / "design.json").exists():
        assert design == read(OUT / "design.json"), "Frozen design changed."
    else:
        write(OUT / "design.json", design)
    call, state, quota = etherscan()
    if not call or quota["creditsAvailable"] < TOTAL_CALLS + 10000:
        raise SystemExit(f"Unable to confirm sufficient standard Etherscan allocation ({state}).")
    n_calls = 0

    def get(params):
        nonlocal n_calls
        if n_calls >= TOTAL_CALLS:
            raise StopCollection("Total Etherscan request cap; saved rows can be resumed after review.")
        n_calls += 1
        status, value = call(params)
        if status in ("http_429", "rate_limit", "http_402", "http_403"):
            raise StopCollection(f"Stopped on provider response: {status}")
        return status, value

    bounds_file = OUT / "bounds.json"
    if bounds_file.exists():
        bounds = read(bounds_file)
    else:
        bounds = [log_block("ethereum", t) for t in (START, ENTRY, END)]
        if any(b is None for b in bounds) or bounds != sorted(set(bounds)):
            raise SystemExit("Could not verify UTC boundary blocks on chain.")
        write(bounds_file, bounds)
    lower, landmark, upper = bounds
    previous = read(HERE / "ethereum_venue_paginated.json")
    cap = next(r for r in previous["rows"]
               if r.get("swaps", {}).get("status") == "page_cap")
    if not (OUT / "capped_control.json.gz").exists():
        try:
            control = verify_capped_page(get, cap["pool"], *previous["blocks"])
        except (AssertionError, ValueError, KeyError, IndexError) as exc:
            raise SystemExit(f"Capped control not verified; did not collect the pilot ({str(exc) or 'log count'}).")
        write(OUT / "capped_control.json.gz", control)
    yield_count = len(read(OUT / "capped_control.json.gz")["swaps"])
    print(f"Verified {yield_count:,} swaps across the original capped page's blocks; starting fixed sample.", flush=True)
    for i, token_id in enumerate(design["token_ids"], 1):
        token = token_id.split(":")[1]
        path = cache / f"{token}.json.gz"
        if path.exists():
            continue
        status, pair = factory_pair(get, token, upper)
        out = {"token_id": token_id, "status": status, "pair": pair}
        if pair:
            if pair["creation_block"] > landmark:
                out["status"] = "pool_created_at_or_after_landmark"
            else:
                try:
                    out["swaps"], out["ranges"] = block_scan(get, pair, lower+1, upper)
                    out["status"] = "covered"
                except (ValueError, IndexError, KeyError, AssertionError) as exc:
                    out["status"] = "incomplete_history"
                    out["reason"] = str(exc) if type(exc) is ValueError and not any(
                        c.isspace() for c in str(exc)) else type(exc).__name__
        elif status != "no_pair_event":
            out["reason"] = status
            out["status"] = "pool_unresolved"
        write(path, out)
        if i % 10 == 0:
            print(f"{i}/100 coins written; {n_calls} standard requests this process.", flush=True)
    print(f"Collection complete. {n_calls} standard requests this process.", flush=True)


if __name__ == "__main__":
    main()
