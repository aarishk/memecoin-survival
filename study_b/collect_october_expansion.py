"""Phase 3 collection (registered in october-expansion/preregistration.md): 400 new Ethereum tokens
(seed 985) with direct Uniswap V2/WETH and Uniswap V3/WETH swap histories, using the same checks as
Phases 1-2. Reads october-duration/ read-only; writes only to october-expansion/. Resumable per token."""
import csv
import sys
import time

import pandas as pd

import collect_october_duration as base
from collect_october_duration import HERE, read, write
from collect_october_venues import V3_SWAP, scan, v3_pools
from controls import etherscan
from discover import CACHE, EVMS
from ethereum_venue import factory_pair

SRC = HERE / "october-duration"
OUT = HERE / "october-expansion"
TOTAL_CALLS, V2_POOL_CALLS, V3_POOL_CALLS = 10000, 1000, 300
N_SAMPLE, SEED = 400, 985
DETERMINISTIC = {"pool_request_cap", "range_or_identity_mismatch", "split_dropped_logs",
                 "single_block_cap_or_timeout", "bad_response"}


def frame():
    """The seed-984 sampling frame, rebuilt exactly as in collect_october_duration.fixed_sample()."""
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
    weth = EVMS["ethereum"][1]
    cohort = pd.read_parquet(CACHE / "labels.parquet", columns=["token_id", "chain"])
    ids = cohort.loc[cohort.chain.eq("ethereum"), "token_id"].str.lower()
    ids = ids[ids.str.fullmatch(r"ethereum:0x[0-9a-f]{40}") & ~ids.isin({"ethereum:" + weth, "ethereum:0x" + "0" * 40})]
    return ids, ids.isin(early | seen | gecko)


def phase3_design():
    ids, excluded = frame()
    prior = read(SRC / "design.json")
    assert ids.is_unique and len(ids) == prior["n_frame"] == 2107 and int(excluded.sum()) == prior["n_prior_excluded"] == 126
    assert ids[~excluded].sort_values().sample(100, random_state=984).tolist() == prior["token_ids"], \
        "Frame rebuild does not reproduce the frozen seed-984 sample."
    remaining = ids[~excluded & ~ids.isin(prior["token_ids"])]
    assert len(remaining) == 1881
    sample = remaining.sort_values().sample(N_SAMPLE, random_state=SEED).tolist()
    assert not set(sample) & set(prior["token_ids"])
    return {"n_frame": 2107, "n_prior_excluded": 126, "n_seed984_excluded": 100, "n_remaining": 1881,
            "seed": SEED, "n_sample": N_SAMPLE, "start_inclusive_utc": prior["start_inclusive_utc"],
            "landmark_utc": prior["landmark_utc"], "end_exclusive_utc": prior["end_exclusive_utc"],
            "bounds_file": "../october-duration/bounds.json", "token_ids": sample}


def retry(fn, definitive, attempts=3):
    """Retry transient provider failures (never deterministic validation failures) up to three times."""
    for i in range(attempts):
        out = fn()
        if definitive(out) or i == attempts - 1:
            return out
        time.sleep(5 * (i + 1))


def collect_token(get, token, lower, upper):
    status, pair = retry(lambda: factory_pair(get, token, upper), lambda o: o[0] in ("ok", "no_pair_event"))
    v2 = {"status": status, "pair": pair}
    if status == "ok":
        v2.update(retry(lambda: scan(get, pair, lower, upper, base.V2_SWAP, V2_POOL_CALLS),
                        lambda o: o["status"] == "covered" or o.get("reason") in DETERMINISTIC))
    status, pools = retry(lambda: v3_pools(get, token, upper), lambda o: o[0] == "ok")
    v3 = {"status": status, "pools": []}
    for pool in pools or []:
        res = retry(lambda: scan(get, pool, lower, upper, V3_SWAP, V3_POOL_CALLS),
                    lambda o: o["status"] == "covered" or o.get("reason") in DETERMINISTIC)
        v3["pools"].append({**pool, **res})
    return {"v2": v2, "v3": v3}


def main():
    (OUT / "tokens").mkdir(exist_ok=True)
    design = phase3_design()
    if (OUT / "design.json").exists():
        assert read(OUT / "design.json") == design, "Frozen Phase 3 design changed."
    else:
        write(OUT / "design.json", design)
    lower, _, upper = read(SRC / "bounds.json")
    call, state, quota = etherscan()
    if not call or quota.get("creditsAvailable", 0) < TOTAL_CALLS + 10000:
        raise SystemExit(f"Cannot confirm enough standard Etherscan allocation ({state}).")
    print(f"Design frozen: {len(design['token_ids'])} tokens, seed {SEED}. "
          f"Etherscan allocation: {quota.get('creditsAvailable')} available.", flush=True)
    n = 0

    def get(params):
        nonlocal n
        if n >= TOTAL_CALLS:
            raise base.StopCollection("Registered 10,000-call budget reached; resume after review.")
        n += 1
        status, value = call(params)
        if status in ("http_429", "rate_limit", "http_402", "http_403"):
            raise base.StopCollection(f"Stopped on provider response: {status}")
        return status, value

    done = 0
    try:
        for i, token_id in enumerate(design["token_ids"], 1):
            path = OUT / "tokens" / f"{token_id.split(':')[1]}.json.gz"
            if path.exists():
                done += 1
                continue
            write(path, {"token_id": token_id, **collect_token(get, token_id.split(":")[1], lower, upper)})
            done += 1
            if i % 20 == 0:
                print(f"{i}/{N_SAMPLE} tokens written; {n} calls this process.", flush=True)
        outcome = "complete"
    except base.StopCollection as exc:
        outcome = f"stopped: {exc}"
    with (OUT / "run_log.jsonl").open("a") as log:
        log.write(f'{{"calls_this_process": {n}, "tokens_done": {done}, "outcome": "{outcome}"}}\n')
    print(f"{outcome}. {done}/{N_SAMPLE} tokens; {n} standard Etherscan calls this process.", flush=True)
    return 0 if outcome == "complete" else 2


if __name__ == "__main__":
    sys.exit(main())
