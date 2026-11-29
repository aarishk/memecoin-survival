"""Phase 2 analysis (registered in october-venues/preregistration.md): token-level endpoint across direct
Uniswap V2/WETH and Uniswap V3/WETH venues, compared with the V2-only resolved set from Phase 1.
Reads october-duration/ and october-persistence/ read-only; writes only to october-venues/."""
from collections import Counter
import time

import numpy as np

from analyze_october_duration import daily_swap_states, day_prices, price_chart
from analyze_october_persistence import endpoint, km_summary
from collect_october_duration import HERE, read, write

SRC = HERE / "october-duration"
OUT = HERE / "october-venues"
HOURLY_BUDGET = 300
UPPER = lambda d, v: True if v[1] is None else v[1]
LOWER = lambda d, v: False if v[1] is None else v[1]


class VenueHourly:
    """Same cache format and behaviour as analyze_october_duration.Hourly. Reads the frozen cache first;
    new requests (at most HOURLY_BUDGET) are written only to october-venues/hourly."""

    def __init__(self):
        self.dir = OUT / "hourly"
        self.dir.mkdir(exist_ok=True)
        self.fetched = len(list(self.dir.glob("*.json")))

    def __call__(self, day):
        for folder in (SRC / "hourly", self.dir):
            if (folder / f"{day}.json").exists():
                return sorted({(x["timestamp"], x["price"]) for x in read(folder / f"{day}.json")})
        if self.fetched >= HOURLY_BUDGET:
            return []
        time.sleep(0.3)
        write(self.dir / f"{day}.json", price_chart(day - 3600, 27, "1h"))
        self.fetched += 1
        return sorted({(x["timestamp"], x["price"]) for x in read(self.dir / f"{day}.json")})


def bounded(states):
    hi, lo = endpoint(states, 30, UPPER), endpoint(states, 30, LOWER)
    return {"upper": hi, "lower": lo, "resolved": hi == lo, "result": hi if hi == lo else None}


def token_venues():
    design = read(SRC / "design.json")
    rows = {r["token_id"]: r for r in read(SRC / "duration_rows.json")}
    out = {}
    for token_id in design["token_ids"]:
        addr = token_id.split(":")[1]
        r, problems = rows[token_id], []
        v2, v2_pool = [], None
        if r["collection_status"] == "covered":
            v2, v2_pool = read(SRC / "logs" / f"{addr}.json.gz")["swaps"], r["pool"]
        elif r["status"] in ("incomplete_history", "pool_created_at_or_after_landmark"):
            path = OUT / "v2_logs" / f"{addr}.json.gz"
            rec = read(path) if path.exists() else {"status": "not_collected"}
            if rec["status"] == "covered":
                v2, v2_pool = rec["swaps"], rec["pair"]["pool"]
            else:
                problems.append(f"v2_{rec['status']}")
        elif r["status"] != "no_pair_event":
            problems.append(f"v2_{r['status']}")
        disc_path = OUT / "v3_discovery" / f"{addr}.json"
        disc = read(disc_path) if disc_path.exists() else {"status": "not_collected", "pools": None}
        v3, pools = [], []
        if disc["status"] != "ok":
            problems.append(f"v3_discovery_{disc['status']}")
        for pool in disc["pools"] or []:
            path = OUT / "v3_logs" / f"{pool['pool']}.json.gz"
            rec = read(path) if path.exists() else {"status": "not_collected"}
            pools.append({**pool, "status": rec["status"], "reason": rec.get("reason"),
                          "swaps": len(rec.get("swaps", []))})
            if rec["status"] == "covered":
                v3.extend(rec["swaps"])
            else:
                problems.append(f"v3_{rec['status']}")
        keys = [(s[2], s[3]) for s in v2 + v3]
        assert len(keys) == len(set(keys)), f"duplicate swap identities for {token_id}"
        out[token_id] = {"v2": v2, "v3": v3, "v2_pool": v2_pool, "v3_pools": pools,
                         "complete": not problems, "problems": problems}
    return out


def main():
    _, landmark, _ = read(SRC / "bounds.json")
    venues = token_venues()
    daily, hourly = day_prices(), VenueHourly()
    valued = read(SRC / "valued_swap_days.json.gz")
    per_token = {}
    for token_id, v in venues.items():
        row = {"complete": v["complete"], "problems": v["problems"],
               "v3_pools": len(v["v3_pools"]),
               "v3_pools_before_landmark": sum(p["creation_block"] <= landmark for p in v["v3_pools"]),
               "v2_pool": v["v2_pool"]}
        if not v["complete"]:
            per_token[token_id] = row
            continue
        v2_wei = sum(int(s[4]) for s in v["v2"])
        v3_wei = sum(int(s[4]) for s in v["v3"])
        row["v3_share"] = v3_wei / (v2_wei + v3_wei) if v2_wei + v3_wei else None
        # V2-only states: the frozen valuation where it exists (Phase 1), else the same method on B1 data.
        if token_id in valued:
            v2_states = {int(k): (x[0], x[1]) for k, x in valued[token_id].items()}
        else:
            v2_states = daily_swap_states(v["v2"], daily, hourly) if v["v2"] else {}
        both_states = daily_swap_states(v["v2"] + v["v3"], daily, hourly) if v["v2"] or v["v3"] else {}
        row["v2_only"] = bounded(v2_states) if v["v2_pool"] else None
        row["v2_v3"] = bounded(both_states)
        row["v2_v3_original_rule"] = endpoint(both_states, 30)["status"]
        per_token[token_id] = row

    complete = {t: r for t, r in per_token.items() if r["complete"]}
    resolved = lambda key: [r[key]["result"] for r in complete.values() if r.get(key) and r[key]["resolved"]]
    shares = [r["v3_share"] for r in complete.values() if r.get("v3_share") is not None]
    paired = Counter()
    for r in complete.values():
        a = r["v2_only"]["result"] if r.get("v2_only") and r["v2_only"]["resolved"] else None
        b = r["v2_v3"]["result"] if r["v2_v3"]["resolved"] else None
        a_el, b_el = bool(a and a["status"] == "eligible"), bool(b and b["status"] == "eligible")
        if a_el and b_el:
            d = b["duration_days"] - a["duration_days"]
            paired["later" if d > 0 else "same" if d == 0 else "earlier"] += 1
        elif b_el and not a_el:
            paired["eligible_only_with_v3"] += 1
        elif a_el and not b_el:
            paired["eligible_only_v2"] += 1
    results = {
        "registration": (OUT / "prereg_sha256.txt").read_text(),
        "tokens": len(per_token), "complete_tokens": len(complete),
        "incomplete": {t: r["problems"] for t, r in per_token.items() if not r["complete"]},
        "tokens_with_v3_pool": sum(r["v3_pools"] > 0 for r in per_token.values()),
        "tokens_with_v3_pool_before_landmark": sum(r["v3_pools_before_landmark"] > 0 for r in per_token.values()),
        "v3_share_complete_tokens_with_swaps": {
            "n": len(shares), "median": float(np.median(shares)) if shares else None,
            "iqr": [float(q) for q in np.percentile(shares, [25, 75])] if shares else None,
            "over_half": sum(s > 0.5 for s in shares), "zero": sum(s == 0 for s in shares)},
        "unresolved_by_bounds": {"v2_only": sum(1 for r in complete.values() if r.get("v2_only") and not r["v2_only"]["resolved"]),
                                 "v2_v3": sum(1 for r in complete.values() if not r["v2_v3"]["resolved"])},
        "v2_v3_original_rule_status": dict(Counter(r["v2_v3_original_rule"] for r in complete.values())),
        "km_v2_only_resolved": km_summary(resolved("v2_only")),
        "km_v2_v3_resolved": km_summary(resolved("v2_v3")),
        "paired": dict(paired),
        "new_hourly_requests": hourly.fetched,
        "per_token": per_token,
    }
    write(OUT / "venues_results.json", results)
    return results


if __name__ == "__main__":
    import json
    res = main()
    res.pop("per_token")
    res.pop("registration")
    print(json.dumps(res, indent=1, default=str))
