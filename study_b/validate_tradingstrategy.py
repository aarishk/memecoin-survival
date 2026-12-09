"""Registered go/no-go test of Trading Strategy daily candles against our Ethereum V2/WETH swap logs
(tradingstrategy-validation/preregistration.md). No network: any price day not already cached stays ambiguous.
Usage: python validate_tradingstrategy.py primary | replication"""
from collections import Counter
import json
import sys

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

import analyze_october_expansion as ae
from analyze_october_duration import daily_swap_states, day_prices
from analyze_october_persistence import endpoint, km_summary
from collect_october_duration import DAY, END, ENTRY, START, HERE, read, write

OUT = HERE / "tradingstrategy-validation"
RAW = OUT / "raw"
ORIG = ae.ORIG


def to_epoch(s):
    """UNIX seconds from integer seconds or any datetime64 unit, naive (UTC) or tz-aware."""
    if np.issubdtype(s.dtype, np.datetime64) or isinstance(s.dtype, pd.DatetimeTZDtype):
        s = pd.to_datetime(s, utc=True)
        return ((s - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)).astype("int64")
    return s.astype("int64")


def no_network(*args, **kwargs):
    raise RuntimeError("network disabled in the validation test")


ae.aod.price_chart = no_network
ae.HOURLY_BUDGET = 0


def gold_primary(daily, hourly):
    """Seed-984 direct V2/WETH pools with complete logs: 91 original plus 3 completed in Phase 2."""
    rows = read(ae.SRC / "duration_rows.json")
    valued = read(ae.SRC / "valued_swap_days.json.gz")
    gold = {}
    for r in rows:
        addr = r["token_id"].split(":")[1]
        if r["collection_status"] == "covered":
            swaps = read(ae.SRC / "logs" / f"{addr}.json.gz")["swaps"]
            states = {int(k): (v[0], v[1]) for k, v in valued[r["token_id"]].items()}
            pool = r["pool"]
        else:
            path = ae.VEN / "v2_logs" / f"{addr}.json.gz"
            if not path.exists():
                continue
            rec = read(path)
            assert rec["status"] == "covered"
            swaps, pool = rec["swaps"], rec["pair"]["pool"]
            states = daily_swap_states(swaps, daily, hourly) if swaps else {}
        gold[pool.lower()] = build(swaps, states)
    assert len(gold) == 94, len(gold)
    return gold


def gold_replication(daily, hourly):
    """Seed-985 direct V2/WETH pools with complete logs."""
    gold = {}
    for token_id in read(ae.OUT / "design.json")["token_ids"]:
        path = ae.OUT / "tokens" / f"{token_id.split(':')[1]}.json.gz"
        if not path.exists():
            continue
        v2 = read(path)["v2"]
        if v2["status"] != "covered":
            continue
        swaps = v2["swaps"]
        gold[v2["pair"]["pool"].lower()] = build(swaps, daily_swap_states(swaps, daily, hourly) if swaps else {})
    return gold


def build(swaps, states):
    return {"states": states,
            "counts": Counter(stamp // DAY * DAY for _, stamp, _, _, wei in swaps if int(wei) > 0),
            "entry_swaps": any(START <= stamp < ENTRY for _, stamp, *_ in swaps),
            "ours": ae.bounded(states, 30, ORIG)}


def theirs(gold):
    pairs = pd.read_parquet(RAW / "pair_universe.parquet",
                            columns=["pair_id", "chain_id", "address", "exchange_slug", "flag_inactive"])
    pairs = pairs[pairs.chain_id.eq(1)].assign(address=lambda d: d.address.str.lower())
    matched = pairs[pairs.address.isin(gold)]
    assert matched.address.is_unique
    table = ds.dataset(RAW / "candles_1d.parquet").to_table(
        filter=ds.field("pair_id").isin(matched.pair_id.astype("uint32").tolist()))
    candles = table.to_pandas()
    candles["t"] = to_epoch(candles["timestamp"])
    by_pair = dict(zip(matched.pair_id, matched.address))
    candles["address"] = candles.pair_id.map(by_pair)
    return matched, candles


def evaluate(gold, matched, candles, latest_candle):
    window = candles[(candles.t >= START) & (candles.t < END)]
    their_days = {a: g.set_index("t") for a, g in window.groupby("address")}
    present = {a for a in gold if a in their_days}
    eligible = {a for a, g in gold.items() if g["ours"] and g["ours"]["status"] == "eligible"}
    any100 = {a for a, g in gold.items() if True in {q for _, q in g["states"].values()}}
    res = {"gold_pools": len(gold), "in_pair_list": int(matched.address.isin(gold).sum()),
           "with_candles_in_window": len(present),
           "flag_inactive_among_matched": int(matched.flag_inactive.fillna(False).sum()),
           "eligible_gold": len(eligible), "any100_gold": len(any100)}

    # Structural checks.
    res["S1_all_utc_midnight"] = bool((candles.t % DAY == 0).all())
    entry_pools = [a for a in present if gold[a]["entry_swaps"]]
    entry_missing = [a for a in entry_pools if not ((their_days[a].index >= START) & (their_days[a].index < ENTRY)).any()]
    res["S2_entry_pools"] = len(entry_pools)
    res["S2_entry_pools_without_entry_candle"] = len(entry_missing)
    res["S2_latest_candle_utc"] = pd.Timestamp(latest_candle, unit="s").isoformat()
    res["S2_pass"] = not entry_missing and latest_candle >= END - DAY
    ratios = [their_days[a].loc[d, "volume"] / usd for a in present for d, (usd, q) in gold[a]["states"].items()
              if usd and usd >= 500 and d in their_days[a].index]
    res["S3_days"] = len(ratios)
    res["S3_median_ratio"] = float(np.median(ratios)) if ratios else None
    res["S3_pass"] = bool(ratios) and 0.95 <= res["S3_median_ratio"] <= 1.05

    # G1 coverage of the pools that matter.
    res["G1_eligible_missing"] = sorted(eligible - present)
    res["G1_any100_present_share"] = len(any100 & present) / len(any100) if any100 else None
    res["G1_quiet_pools_present"] = f"{len(present - any100)}/{len(set(gold) - any100)}"
    res["G1_pass"] = not res["G1_eligible_missing"] and res["G1_any100_present_share"] >= 0.95

    # G2-G4 day-level agreement on matched pools.
    swap_days = missing = q100 = q100_missing = agree = compared = 0
    disagreements, count_match, count_days = [], 0, 0
    for a in present:
        g, t = gold[a], their_days[a]
        for d, (usd, q) in g["states"].items():
            has = d in t.index
            swap_days += 1
            missing += not has
            if q is True:
                q100 += 1
                q100_missing += not has
            if q is not None and has:
                compared += 1
                same = (t.loc[d, "volume"] >= 100) == q
                agree += same
                if not same:
                    disagreements.append({"pool": a, "day": pd.Timestamp(d, unit="s").date().isoformat(),
                                          "ours_usd": round(usd, 2), "theirs_usd": round(float(t.loc[d, "volume"]), 2)})
            if has and g["counts"].get(d):
                count_days += 1
                count_match += int(t.loc[d, "buys"] + t.loc[d, "sells"]) == g["counts"][d]
    res["G2_swap_days"], res["G2_missing_share"] = swap_days, missing / swap_days if swap_days else None
    res["G2_qualifying_days"], res["G2_qualifying_days_missing"] = q100, q100_missing
    res["G2_pass"] = swap_days > 0 and missing / swap_days <= 0.01 and q100_missing == 0
    res["G3_compared"], res["G3_agreement"] = compared, agree / compared if compared else None
    res["G3_disagreements"] = disagreements
    res["G3_pass"] = compared > 0 and agree / compared >= 0.99 and all(95 <= x["ours_usd"] <= 105 for x in disagreements)
    res["G4_days"], res["G4_exact_share"] = count_days, count_match / count_days if count_days else None
    res["G4_pass"] = count_days > 0 and count_match / count_days >= 0.95

    # G5 endpoint from their candles (no candle = $0).
    theirs_end = {}
    for a in gold:
        t = their_days.get(a)
        states = {} if t is None else {int(d): (float(v), float(v) >= 100) for d, v in t["volume"].items()}
        theirs_end[a] = endpoint(states, 30)
    same = sum(theirs_end[a] == gold[a]["ours"] for a in eligible)
    ours_km = km_summary([gold[a]["ours"] for a in gold if gold[a]["ours"]])
    their_km = km_summary(list(theirs_end.values()))
    res["G5_identical_eligible"] = f"{same}/{len(eligible)}"
    res["G5_ours_km"] = {k: ours_km.get(k) for k in ("eligible", "events", "median_days", "median_ci")}
    res["G5_theirs_km"] = {k: their_km.get(k) for k in ("eligible", "events", "median_days", "median_ci")}
    res["G5_pass"] = (len(eligible) > 0 and same / len(eligible) >= 0.90 and ours_km.get("median_days") is not None
                      and their_km.get("median_days") is not None
                      and abs(ours_km["median_days"] - their_km["median_days"]) <= 14)
    gates = ("S1_all_utc_midnight", "S2_pass", "S3_pass", "G1_pass", "G2_pass", "G3_pass", "G4_pass", "G5_pass")
    res["verdict"] = "GO" if all(res[g] for g in gates) else "NO-GO"
    res["failed"] = [g for g in gates if not res[g]]
    return res


def main(which):
    daily, hourly = day_prices(), ae.Hourly()
    gold = gold_primary(daily, hourly) if which == "primary" else gold_replication(daily, hourly)
    matched, candles = theirs(gold)
    latest = int(to_epoch(ds.dataset(RAW / "candles_1d.parquet").to_table(columns=["timestamp"]).column(0).to_pandas()).max())
    res = {"set": which, "registration": (OUT / "prereg_sha256.txt").read_text(), **evaluate(gold, matched, candles, latest)}
    v3 = [p["pool"] for f in (ae.VEN / "v3_discovery").glob("*.json") for p in (read(f)["pools"] or [])]
    if which == "primary":
        pairs = pd.read_parquet(RAW / "pair_universe.parquet", columns=["chain_id", "address", "exchange_slug"])
        res["v3_informational"] = {"v3_pools": len(v3), "in_pair_list": int(
            pairs[pairs.chain_id.eq(1)].address.str.lower().isin(v3).sum())}
    write(OUT / f"validation_{which}.json", res)
    return res


if __name__ == "__main__":
    out = main(sys.argv[1])
    out.pop("registration")
    print(json.dumps(out, indent=1, default=str))
