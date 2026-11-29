"""Single-venue feasibility check on the 15 frozen Ethereum sample coins."""
from collections import defaultdict
from datetime import datetime, timezone
import json

from controls import V2_SWAP, epoch, etherscan, log_block, quote_amount
from discover import EVMS, HERE, request

PAIR_CREATED = "0x0d3648bd0f6ba80134a33ba9275ac585d9d315f0ad8355cddefde31afa28d0e9"
DAY = 86400
ENTRY = epoch("2024-10-15")
END = epoch("2026-11-16")


def load_price_days():
    prices = {}
    for t in range(ENTRY, END, DAY*60):
        n = min(60, (END-t)//DAY)
        s, data = request(f"https://coins.llama.fi/chart/coingecko:ethereum?start={t+DAY//2}&span={n}&period=1d")
        if s != "ok" or not isinstance(data, dict):
            continue
        for row in data.get("coins", {}).get("coingecko:ethereum", {}).get("prices", []):
            qt = row["timestamp"]
            d = qt//DAY*DAY
            if t <= d < t+n*DAY and abs(qt-d-DAY//2) <= 4*3600 and row["price"] > 0:
                if d not in prices or abs(qt-d-DAY//2) < abs(prices[d]["timestamp"]-d-DAY//2):
                    prices[d] = row
    return prices


def factory_pair(get, token, last_block):
    factory, weth = EVMS["ethereum"]
    t0, t1 = sorted((token, weth))
    pad = lambda a: "0x" + a[2:].zfill(64)
    status, rows = get({"module": "logs", "action": "getLogs", "address": factory,
                        "topic0": PAIR_CREATED, "topic1": pad(t0), "topic2": pad(t1),
                        "topic0_1_opr": "and", "topic1_2_opr": "and",
                        "fromBlock": 10000000, "toBlock": last_block, "page": 1, "offset": 10})
    if status != "ok":
        return status, None
    if not rows:
        return "no_pair_event", None
    if len(rows) != 1:
        return "ambiguous_pair", None
    row = rows[0]
    if (row["address"].lower() != factory or row["topics"] != [PAIR_CREATED, pad(t0), pad(t1)]
            or len(row["data"]) != 130):
        return "unverified_pair", None
    return "ok", {"pool": "0x"+row["data"][26:66].lower(),
                  "creation_tx": row["transactionHash"], "creation_block": int(row["blockNumber"], 16),
                  "weth_side": int(t1 == weth)}


def swaps(get, pair, first_block, last_block, price):
    rows = []
    for page in range(1, 6):
        status, batch = get({"module": "logs", "action": "getLogs", "address": pair["pool"],
                             "topic0": V2_SWAP, "fromBlock": max(first_block, pair["creation_block"]),
                             "toBlock": last_block, "page": page, "offset": 1000})
        if status != "ok" or not isinstance(batch, list):
            return {"status": status if status != "ok" else "bad_response",
                    "page": page, "returned_swaps": len(rows)}
        rows.extend(batch)
        if len(batch) < 1000:
            break
    else:
        return {"status": "page_cap", "returned_swaps": len(rows)}
    n = len(rows)
    counts, notional = defaultdict(int), defaultdict(float)
    keys = set()
    for row in rows:
        t = int(row["timeStamp"], 16)
        block = int(row["blockNumber"], 16)
        key = (row["transactionHash"], row["logIndex"])
        if (not ENTRY <= t < END or not first_block <= block <= last_block
                or row["address"].lower() != pair["pool"] or row["topics"][0] != V2_SWAP or key in keys):
            return {"status": "range_or_identity_mismatch", "returned_swaps": n}
        keys.add(key)
        day = t//DAY*DAY
        counts[day] += 1
        notional[day] += quote_amount(row, pair["weth_side"])/1e18
    priced = {str(datetime.fromtimestamp(day, timezone.utc).date()): value*price[day]["price"]
              for day, value in sorted(notional.items()) if day in price}
    return {"status": "ok" if len(priced) == len(counts) else "unpriced_swap_days",
            "returned_swaps": n, "pages": page, "days_with_swaps": len(counts), "days_priced": len(priced),
            "priced_days_at_or_over_100": sum(v >= 100 for v in priced.values()),
            "approx_usd_on_priced_swap_days": priced}


def main():
    get, state, quota = etherscan()
    if get is None:
        raise SystemExit(f"Etherscan usage cannot be confirmed: {state}")
    cohort = json.loads((HERE / "cohort_discovery.json").read_text())["ethereum"]
    last = cohort["cutoff_block"]["height"]
    before = log_block("ethereum", ENTRY)
    if before is None:
        raise SystemExit("Could not verify the Ethereum entry UTC block range.")
    rows = []
    prices = load_price_days()
    for row in cohort["rows"]:
        token = row["token_id"].split(":", 1)[1].lower()
        state, pool = factory_pair(get, token, last)
        out = {"token_id": row["token_id"], "factory_state": state, "pool": pool}
        if pool:
            out["already_listed"] = (pool["pool"] in row["snapshot_pools"] or
                                     pool["pool"] in {x["pool"] for x in row["dex_live"]})
            out["swaps"] = swaps(get, pool, before+1, last, prices)
        rows.append(out)
    report = {"venue": "Ethereum Uniswap V2 direct WETH pair only",
              "scope": "Diagnostics only; do not interpret as all-pool coin activity.",
              "blocks": [before+1, last], "prices_available": len(prices),
              "utc_days": (END-ENTRY)//DAY, "rows": rows}
    with (HERE / "ethereum_venue.json").open("x") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    print("Ethereum venue prices", len(prices), "/", report["utc_days"])
    for row in rows:
        print(row["factory_state"], row.get("already_listed"), row.get("swaps", {}).get("status"),
              row.get("swaps", {}).get("returned_swaps"))


if __name__ == "__main__":
    main()
