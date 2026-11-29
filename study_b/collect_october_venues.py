"""Phase 2 collection (registered in october-venues/preregistration.md): complete the remaining direct
V2/WETH histories (B1) and add Uniswap V3 WETH pools (B2) for the frozen seed-984 sample.

Reads ../october-duration read-only; writes only to october-venues/. Resumable: every pool/token result is a
separate file, and existing files are skipped. Stops on any 429/402/403/rate-limit response or at the
registered 5,000-call budget."""
import json
import sys
from unittest.mock import patch

import collect_october_duration as base
from collect_october_duration import HERE, block_scan, read, write
from controls import V3_SWAP, etherscan
from discover import EVMS

SRC = HERE / "october-duration"
OUT = HERE / "october-venues"
V3_FACTORY = "0x1f98431c8ad98523631ae4a59f267346ea31f984"
V3_FACTORY_BLOCK = 12369621
V3_INIT_CODE_HASH = "e34f199b19b2b4f47f68442619d555527d244f78a3297ea89325f843f87b8b54"
TOTAL_CALLS, V2_POOL_CALLS, V3_POOL_CALLS = 5000, 1000, 300
WETH = EVMS["ethereum"][1]


def keccak(data: bytes) -> bytes:
    from Crypto.Hash import keccak as k
    return k.new(digest_bits=256, data=data).digest()


POOL_CREATED = "0x" + keccak(b"PoolCreated(address,address,uint24,int24,address)").hex()
pad = lambda a: "0x" + a[2:].lower().zfill(64)


def v3_address(t0: str, t1: str, fee: int) -> str:
    salt = keccak(bytes.fromhex(pad(t0)[2:]) + bytes.fromhex(pad(t1)[2:]) + fee.to_bytes(32, "big"))
    return "0x" + keccak(b"\xff" + bytes.fromhex(V3_FACTORY[2:]) + salt + bytes.fromhex(V3_INIT_CODE_HASH))[-20:].hex()


def v3_pools(get, token: str, last_block: int):
    t0, t1 = sorted((token.lower(), WETH))
    status, rows = get({"module": "logs", "action": "getLogs", "address": V3_FACTORY, "topic0": POOL_CREATED,
                        "topic1": pad(t0), "topic2": pad(t1), "topic0_1_opr": "and", "topic1_2_opr": "and",
                        "fromBlock": V3_FACTORY_BLOCK, "toBlock": last_block, "page": 1, "offset": 100})
    if status != "ok" or not isinstance(rows, list):
        return status, None
    if len(rows) >= 100:
        return "too_many_pools", None
    pools = []
    for row in rows:
        topics = [t.lower() for t in row["topics"]]
        if (row["address"].lower() != V3_FACTORY or len(topics) != 4
                or topics[:3] != [POOL_CREATED, pad(t0), pad(t1)] or len(row["data"]) != 130):
            return "unverified_pool_event", None
        fee, pool = int(topics[3], 16), "0x" + row["data"][-40:].lower()
        if pool != v3_address(t0, t1, fee):
            return "create2_mismatch", None
        pools.append({"pool": pool, "fee": fee, "creation_block": int(row["blockNumber"], 16),
                      "creation_tx": row["transactionHash"].lower(), "weth_side": int(t1 == WETH)})
    return "ok", sorted(pools, key=lambda p: p["creation_block"])


def scan(get, pair, lower, upper, topic, cap):
    """The primary study's block_scan(), unchanged, with the Swap topic and per-pool budget set explicitly."""
    with patch.object(base, "V2_SWAP", topic), patch.object(base, "POOL_CALLS", cap):
        try:
            swaps, ranges = block_scan(get, pair, lower + 1, upper)
            return {"status": "covered", "swaps": swaps, "ranges": ranges}
        except (ValueError, IndexError, KeyError, AssertionError) as exc:
            reason = str(exc) if type(exc) is ValueError and not any(c.isspace() for c in str(exc)) else type(exc).__name__
            return {"status": "incomplete_history", "reason": reason}


def main():
    for sub in ("v3_discovery", "v3_logs", "v2_logs"):
        (OUT / sub).mkdir(exist_ok=True)
    design = read(SRC / "design.json")
    lower, _, upper = read(SRC / "bounds.json")
    rows = {r["token_id"]: r for r in read(SRC / "duration_rows.json")}
    call, state, quota = etherscan()
    if not call or quota.get("creditsAvailable", 0) < TOTAL_CALLS + 10000:
        raise SystemExit(f"Cannot confirm enough standard Etherscan allocation ({state}).")
    print(f"Etherscan allocation checked: {quota.get('creditsAvailable')} available, {quota.get('limitInterval')}.", flush=True)
    log = (OUT / "run_log.jsonl").open("a")
    n = 0

    def get(params):
        nonlocal n
        if n >= TOTAL_CALLS:
            raise base.StopCollection("Registered 5,000-call budget reached; resume after review.")
        n += 1
        status, value = call(params)
        if status in ("http_429", "rate_limit", "http_402", "http_403"):
            raise base.StopCollection(f"Stopped on provider response: {status}")
        return status, value

    try:
        # B2 discovery first: one request per token.
        for token_id in design["token_ids"]:
            path = OUT / "v3_discovery" / f"{token_id.split(':')[1]}.json"
            if not path.exists():
                status, pools = v3_pools(get, token_id.split(":")[1], upper)
                write(path, {"token_id": token_id, "status": status, "pools": pools})
        print(f"V3 discovery done; {n} calls.", flush=True)

        # B1: the two capped V2 pairs and the V2 pair created after the landmark.
        for token_id, r in rows.items():
            if r["status"] not in ("incomplete_history", "pool_created_at_or_after_landmark"):
                continue
            path = OUT / "v2_logs" / f"{token_id.split(':')[1]}.json.gz"
            if path.exists():
                continue
            pair = read(SRC / "logs" / f"{token_id.split(':')[1]}.json.gz")["pair"]
            result = scan(get, pair, lower, upper, base.V2_SWAP, V2_POOL_CALLS)
            write(path, {"token_id": token_id, "pair": pair, **result})
            print(f"B1 {pair['pool']}: {result['status']} ({len(result.get('swaps', []))} swaps); {n} calls.", flush=True)

        # B2 swaps for every accepted V3 pool.
        for token_id in design["token_ids"]:
            disc = read(OUT / "v3_discovery" / f"{token_id.split(':')[1]}.json")
            for pool in disc["pools"] or []:
                path = OUT / "v3_logs" / f"{pool['pool']}.json.gz"
                if path.exists():
                    continue
                result = scan(get, pool, lower, upper, V3_SWAP, V3_POOL_CALLS)
                write(path, {"token_id": token_id, "pair": pool, **result})
                print(f"V3 {pool['pool']} fee {pool['fee']}: {result['status']} "
                      f"({len(result.get('swaps', []))} swaps); {n} calls.", flush=True)
        outcome = "complete"
    except base.StopCollection as exc:
        outcome = f"stopped: {exc}"
    log.write(json.dumps({"calls_this_process": n, "outcome": outcome}) + "\n")
    log.close()
    print(f"{outcome}. {n} standard Etherscan calls this process.", flush=True)
    return 0 if outcome == "complete" else 2


if __name__ == "__main__":
    sys.exit(main())
