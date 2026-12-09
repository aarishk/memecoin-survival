"""Bounded pool-discovery diagnostic, not a label generator."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime, timezone
import json
import time

import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
CACHE = HERE.parent / "cache"
CUTOFF = int(datetime(2026, 11, 16, tzinfo=timezone.utc).timestamp())
EVMS = {
    "ethereum": ("0x5c69bee701ef814a2b6a3edd4b1652cb9cc5aa6f", "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"),
    "bsc": ("0xca143ce32fe78f1f7019d7d551a6402fc5350c73", "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c"),
    "base": ("0x8909dc15e40173ff4699343b6eb8132c65e18ec6", "0x4200000000000000000000000000000000000006"),
}
LLAMA = {"ethereum": "ethereum", "bsc": "bsc", "base": "base"}


def request(url, payload=None):
    try:
        resp = requests.request("POST" if payload else "GET", url, json=payload,
                                timeout=12, allow_redirects=False)
        if resp.status_code == 200:
            return "ok", resp.json()
        return f"http_{resp.status_code}", None
    except (ValueError, requests.RequestException) as exc:
        return type(exc).__name__, None


def public_rpc(chain, method, params):
    code, body = request(f"https://{chain}-rpc.publicnode.com",
                         {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    if code != "ok":
        return code, None
    if not isinstance(body, dict) or "result" not in body:
        message = ((body or {}).get("error") or {}).get("message", "").lower()
        return ("archive_unavailable" if "trie" in message or "historical state" in message
                else "rpc_error"), None
    return "ok", body["result"]


def canon(chain, address):
    return address if chain == "solana" else address.lower()


def factory_lookup(chain, address, block):
    factory, quote = EVMS[chain]
    calldata = "0xe6a43905" + address.removeprefix("0x").zfill(64) + quote[2:].zfill(64)
    state, value = public_rpc(chain, "eth_call", [{"to": factory, "data": calldata}, hex(block)])
    if state != "ok" or not isinstance(value, str) or len(value) != 66:
        return (state if state != "ok" else "bad_result"), None
    return ("ok", "0x" + value[-40:].lower()) if int(value, 16) else ("ok", None)


def live_pairs(chain, token):
    state, data = request(f"https://api.dexscreener.com/token-pairs/v1/{chain}/{token}")
    if state != "ok" or not isinstance(data, list):
        return state if state != "ok" else "bad_result", (), None
    pools = []
    for p in data:
        if not isinstance(p, dict) or p.get("chainId") != chain or not p.get("pairAddress"):
            continue
        addresses = (p.get(k, {}).get("address", "") for k in ("baseToken", "quoteToken"))
        if token not in [canon(chain, a) for a in addresses]:
            continue
        pools.append({"pool": canon(chain, p["pairAddress"]), "dex": p.get("dexId"),
                      "created_ms": p.get("pairCreatedAt")})
    return "ok", pools, len(data)


def capture(rows):
    chain = rows[0]["chain"]
    block = None
    block_status = "not_applicable"
    block_info = None
    if chain in EVMS:
        block_status, block_info = request(f"https://coins.llama.fi/block/{LLAMA[chain]}/{CUTOFF-1}")
        if block_status == "ok" and isinstance(block_info, dict) and "height" in block_info:
            candidate = int(block_info["height"])
            # Verify cutoff and the subsequent block on the chain itself.
            for _ in range(4):
                s1, b1 = public_rpc(chain, "eth_getBlockByNumber", [hex(candidate), False])
                s2, b2 = public_rpc(chain, "eth_getBlockByNumber", [hex(candidate+1), False])
                if s1 != "ok" or s2 != "ok" or not b1 or not b2:
                    break
                t1, t2 = int(b1["timestamp"], 16), int(b2["timestamp"], 16)
                if t1 < CUTOFF <= t2:
                    block, block_status, block_info = candidate, "verified", {
                        "height": candidate, "timestamp": t1, "next_timestamp": t2}
                    break
                candidate += 1 if t2 < CUTOFF else -1
        if block is None:
            block_info = None
            block_status = "cutoff_not_verified"
    for row in rows:
        addr = canon(chain, row["token_id"].split(":", 1)[1])
        row["dex_status"], row["dex_live"], row["dex_raw_count"] = live_pairs(chain, addr)
        row["factory_status"], row["factory_pool"] = (
            factory_lookup(chain, addr, block) if block is not None else (block_status, None))
        time.sleep(0.35)
    return chain, block_info, rows


def main():
    labels = pd.read_parquet(CACHE / "labels.parquet").sort_values("token_id")
    assert len(labels) == 20692 and labels.token_id.is_unique
    grouped = dict(tuple(labels.groupby("chain")))
    pairs = {}
    for name in ("a", "b"):
        frame = pd.read_parquet(CACHE / f"dex_{name}_pairs.parquet")
        for (chain, addr), rows in frame.groupby(["chain", "match_address"]):
            pairs.setdefault(f"{chain}:{canon(chain, addr)}", set()).update(
                canon(chain, a) for a in rows.pair_address if isinstance(a, str))
    sample = []
    for chain, frame in grouped.items():
        rows = frame.sample(n=15, random_state=983)[["token_id", "chain", "survive"]].to_dict("records")
        for row in rows:
            address = canon(chain, row["token_id"].split(":", 1)[1])
            row["snapshot_pools"] = sorted(pairs.get(f"{chain}:{address}", set()))
        sample.append(rows)
    with ThreadPoolExecutor(max_workers=4) as executor:
        result = list(executor.map(capture, sample))
    output = HERE / "cohort_discovery.json"
    with output.open("x") as stream:
        json.dump({chain: {"cutoff_block": block, "rows": rows} for chain, block, rows in result}, stream, indent=2)
        stream.write("\n")
    for chain, block, rows in result:
        print(chain, "snapshot/live/factory:",
              sum(bool(r["snapshot_pools"]) for r in rows),
              sum(bool(r["dex_live"]) for r in rows),
              sum(bool(r["factory_pool"]) for r in rows),
              "live errors", sum(r["dex_status"] != "ok" for r in rows),
              "factory states", sorted({r["factory_status"] for r in rows}))


if __name__ == "__main__":
    main()
