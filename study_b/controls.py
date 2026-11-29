"""Historical swap access and a small OHLCV comparison. Does not write survival labels."""
import base64
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import json
import re
import time

import requests

from discover import CACHE, HERE, public_rpc, request

V2_SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
V3_SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
V2_MINT = "0x4c209b5fc8ad50758f13e2e1088ba56a560dff690a1c6fef26394f4c03821c4f"
V2_BURN = "0xdccd412f0b1252819cb1fd330b93224ca42612892bb3f4f789976e6d81936496"
RAYDIUM_V4 = "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8"
GAP_POOL = "5TXm8JnCW3Wg8XhBxXhaYzweLgcR8ZdEmyKoMTm8JgtC"


def epoch(iso):
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp())


def etherscan():
    line = next(s for s in (Path.home() / "Downloads" / "TExt.txt").read_text().splitlines()
                if "etherscan" in s.lower())
    key = re.search(r"\b[A-Za-z0-9]{32,40}\b", line).group()

    def call(params):
        time.sleep(0.4)
        try:
            r = requests.get("https://api.etherscan.io/v2/api",
                             params={**params, "chainid": "1", "apikey": key},
                             timeout=15, allow_redirects=False)
            if r.status_code != 200:
                return f"http_{r.status_code}", None
            j = r.json()
            if j["status"] == "1":
                return "ok", j["result"]
            if "query timeout" in str(j.get("result", "")).lower():
                return "range_timeout", None
            if "rate limit" in str(j.get("result", "")).lower():
                return "rate_limit", None
            return ("ok", []) if j.get("message") == "No records found" else ("api_error", None)
        except (KeyError, ValueError, requests.RequestException) as exc:
            return type(exc).__name__, None

    state, usage = call({"module": "getapilimit", "action": "getapilimit"})
    quotas = {k: usage[k] for k in ("creditLimit", "creditsAvailable", "limitInterval")} if isinstance(usage, dict) else {}
    # 100k/day is shared by Free and Lite. Requests below remain far inside the
    # regular allocation on either and cannot reach an overage threshold.
    return (call if quotas.get("creditsAvailable", 0) >= 100
            and quotas.get("limitInterval") == "daily" else None), state, quotas


def log_block(chain, ts):
    # DefiLlama resolves the timestamp to a candidate block. Independently
    # verify the two adjacent block timestamps before calling a day complete.
    status, val = request(f"https://coins.llama.fi/block/{chain}/{ts-1}")
    if status != "ok" or not isinstance(val, dict) or "height" not in val:
        return None
    n = int(val["height"])
    for _ in range(4):
        status, block = public_rpc(chain, "eth_getBlockByNumber", [hex(n), False])
        status2, nxt = public_rpc(chain, "eth_getBlockByNumber", [hex(n+1), False])
        if status != "ok" or status2 != "ok" or not block or not nxt:
            return None
        t1, t2 = int(block["timestamp"], 16), int(nxt["timestamp"], 16)
        if t1 < ts <= t2:
            return n
        n += 1 if t2 < ts else -1
    return None


def evm_logs(chain, pool, start, end, get=None):
    a, b = log_block(chain, start), log_block(chain, end)
    if a is None or b is None or b < a:
        return {"status": "unverified_range"}, []
    if chain == "ethereum" and get:
        # Exactly one page; never call it complete if it reaches the cap.
        status, logs = get({"module": "logs", "action": "getLogs", "address": pool,
                            "fromBlock": a+1, "toBlock": b, "page": 1, "offset": 1000})
    else:
        status, logs = public_rpc(chain, "eth_getLogs", [
            {"address": pool, "fromBlock": hex(a+1), "toBlock": hex(b)}])
    if status != "ok" or not isinstance(logs, list):
        return {"status": status if status != "ok" else "bad_result",
                "blocks": [a+1, b]}, []
    keys = [(l["transactionHash"], l["logIndex"]) for l in logs]
    if len(keys) != len(set(keys)) or not all(
            l["address"].lower() == pool.lower() and a < int(l["blockNumber"], 16) <= b
            and not l.get("removed", False) and l.get("topics") for l in logs):
        return {"status": "invalid_logs", "blocks": [a+1, b]}, []
    topics = Counter(l["topics"][0].lower() for l in logs)
    mint_or_burn = [l for l in logs if l["topics"][0].lower() in (V2_MINT, V2_BURN)]
    swaps = [l for l in logs if l["topics"][0].lower() in (V2_SWAP, V3_SWAP)]
    return {"status": "page_cap" if len(logs) >= 1000 else "ok",
            "blocks": [a+1, b], "n_logs": len(logs), "topics": dict(topics),
            "n_swaps": len(swaps), "example_swap_hash": swaps[0]["transactionHash"] if swaps else None,
            "v2_mints_or_burns": len(mint_or_burn),
            "example_liquidity_hash": mint_or_burn[0]["transactionHash"] if mint_or_burn else None}, swaps


def quote_amount(log, side):
    """Absolute amount of one quote leg (do not count both token legs)."""
    data = log["data"][2:]
    topic = log["topics"][0].lower()
    signed = topic == V3_SWAP
    assert topic in (V2_SWAP, V3_SWAP) and len(data) >= (128 if signed else 256)
    word = lambda i: int.from_bytes(bytes.fromhex(data[i*64:(i+1)*64]), "big", signed=signed)
    return abs(word(side)) if signed else abs(word(side) - word(side+2))


def evm(chain):
    controls = {"ethereum": "0xb4e16d0168e52d35cacd2c6185b44281ec28c9dc",
                "bsc": "0x16b9a82891338f9ba80e2d6970fdda79d1eb0dae",
                "base": "0x6c561b446416e1a00e8e93e221854d6ea4171372"}
    get, state, quota = etherscan() if chain == "ethereum" else (None, "keyless", {})
    out = {"control_pool": controls[chain], "account_check": state, "quota": quota}
    for date in ("2024-10-25", "2026-11-15"):
        start = epoch(date)
        out[date] = evm_logs(chain, controls[chain], start, start+600, get)[0]
    if chain != "ethereum" or get is None:
        return chain, out
    pool = "0x16ac64ddfacca437be7fe0da0c45bcd97227588a"
    weth = "c02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
    token0 = public_rpc(chain, "eth_call", [{"to": pool, "data": "0x0dfe1681"}, "latest"])
    token1 = public_rpc(chain, "eth_call", [{"to": pool, "data": "0xd21220a7"}, "latest"])
    side = next((i for i, (s, v) in enumerate((token0, token1))
                 if s == "ok" and isinstance(v, str) and v[-40:] == weth), None)
    out["overlap"] = {"pool": pool, "weth_side": side, "days": {}}
    if side is None:
        return chain, out
    gecko = json.loads((CACHE / "pool_duration_gecko" / f"2026-11-15_eth_{pool}.json").read_text())
    ref = {int(row[0]): row[5] for row in gecko["body"]["data"]["attributes"]["ohlcv_list"]}
    for date in ("2026-07-27", "2026-11-15"):
        start = epoch(date)
        measured, swaps = evm_logs(chain, pool, start, start+86400, get)
        p_status, price = request(f"https://coins.llama.fi/prices/historical/{start+43200}/coingecko:ethereum")
        p = (price or {}).get("coins", {}).get("coingecko:ethereum", {})
        measured["gecko_usd"] = ref.get(start)
        if measured["status"] == "ok" and p_status == "ok" and p and abs(p["timestamp"]-(start+43200)) <= 3600*4:
            measured["quote_eth"] = sum(quote_amount(l, side) for l in swaps)/1e18
            measured["eth_usd_reference"] = p["price"]
            measured["eth_price_timestamp"] = p["timestamp"]
            measured["approx_usd"] = measured["quote_eth"]*p["price"]
        out["overlap"]["days"][date] = measured
    return chain, out


def raydium_logs(meta):
    stack, seen = [], []
    for line in meta.get("logMessages") or []:
        m = re.match(r"^Program (\w+) invoke \[\d+\]", line)
        close = re.match(r"^Program (\w+) (?:success|failed:)", line)
        if m:
            stack.append(m[1])
        elif close and stack and stack[-1] == close[1]:
            stack.pop()
        elif stack and stack[-1] == RAYDIUM_V4 and line.startswith("Program log: ray_log: "):
            seen.append(base64.b64decode(line.rsplit(" ", 1)[1], validate=True)[0])
    return seen


def solana():
    def rpc(method, params):
        state, data = request("https://api.mainnet-beta.solana.com",
                              {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        return state, data.get("result") if isinstance(data, dict) else None

    state, result = rpc("getSignaturesForAddress", [GAP_POOL, {"limit": 1000, "commitment": "finalized"}])
    out = {"source": "official public Solana RPC", "pool": GAP_POOL, "http_state": state,
           "n_signatures": len(result or [])}
    if not result:
        return "solana", out
    usable = [r for r in result if r.get("blockTime")]
    lo, hi = epoch("2026-10-24"), epoch("2026-11-16")
    _, info = rpc("getAccountInfo", [GAP_POOL, {"encoding": "base64", "dataSlice": {"offset": 0, "length": 0}}])
    out["account_owner"] = ((info or {}).get("value") or {}).get("owner")
    out["gap_signature_count"] = sum(lo <= r["blockTime"] < hi for r in usable)
    out["null_timestamps"] = len(result)-len(usable)
    out["newest_timestamp"] = max(r["blockTime"] for r in usable)
    out["oldest_timestamp"] = min(r["blockTime"] for r in usable)
    for label, rows in (
        ("before_gap", [r for r in usable if r["blockTime"] < lo][:1]),
        ("after_gap", [r for r in usable if r["blockTime"] >= hi][-1:]),
        ("late_2024", [r for r in usable if r["blockTime"] < epoch("2025-01-01")][:1]),
    ):
        if not rows:
            continue
        row = rows[0]
        status, data = rpc("getTransaction", [row["signature"], {"maxSupportedTransactionVersion": 0,
                                                                 "encoding": "jsonParsed"}])
        meta = (data or {}).get("meta") or {}
        msg = ((data or {}).get("transaction") or {}).get("message") or {}
        pool_instruction = any(ix.get("programId") == RAYDIUM_V4 and GAP_POOL in ix.get("accounts", [])
                               for ix in list(msg.get("instructions", [])) +
                               [i for g in (meta.get("innerInstructions") or []) for i in g["instructions"]])
        types = raydium_logs(meta)
        # A routed multi-pool transaction can have other Raydium swap logs.
        # Conservatively require a single Raydium log and a pool instruction.
        out[label] = {"timestamp": row["blockTime"], "signature": row["signature"],
                      "status": status, "pool_instruction": pool_instruction, "ray_log_types": types,
                      "confirmed_swap": bool(data and meta.get("err") is None and pool_instruction
                                             and out["account_owner"] == RAYDIUM_V4 and types in ([3], [4]))}
    return "solana", out


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        s = pool.submit(solana)
        result = dict(pool.map(evm, ("ethereum", "bsc", "base")))
        result.update([s.result()])
    with (HERE / "archive_controls.json").open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    for chain, out in result.items():
        print(chain, {name: (x.get("status"), x.get("n_swaps")) for name, x in out.items()
                      if name.startswith(("2024-", "2026-"))},
              out.get("gap_signature_count", ""), out.get("overlap", {}).get("weth_side", ""))
