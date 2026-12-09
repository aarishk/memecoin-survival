"""Price and evaluate the fixed October landmark study from collected swap logs."""
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime, timezone
import math
import time

import pandas as pd

from collect_october_duration import DAY, END, ENTRY, OUT, START, block_scan, read, write
from controls import etherscan, log_block
from discover import CACHE, EVMS, request

PRICE_ID = "coingecko:ethereum"
THRESHOLD = 100


def price_chart(t, n, step):
    status, data = request(f"https://coins.llama.fi/chart/{PRICE_ID}?start={t}&span={n}&period={step}")
    if status != "ok" or not isinstance(data, dict):
        return []
    rows = data.get("coins", {}).get(PRICE_ID, {}).get("prices", [])
    return [p for p in rows if isinstance(p["timestamp"], int) and 0 < p["price"] < math.inf]


def day_prices():
    path = OUT / "noon_prices.json"
    if not path.exists():
        all_days = {}
        for start in range(START, END, 60*DAY):
            n = min(60, (END-start)//DAY)
            for p in price_chart(start+DAY//2, n, "1d"):
                t = p["timestamp"]
                day = t//DAY*DAY
                if start <= day < start+n*DAY and abs(t-day-DAY//2) <= 4*3600:
                    if day not in all_days or abs(t-day-DAY//2) < abs(all_days[day]["timestamp"]-day-DAY//2):
                        all_days[day] = p
        write(path, all_days)
    return {int(k): v["price"] for k, v in read(path).items()}


class Hourly:
    def __init__(self):
        self.dir = OUT / "hourly"
        self.dir.mkdir(exist_ok=True)
        self.fetched = len(list(self.dir.glob("*.json")))

    def __call__(self, day):
        key = self.dir / f"{day}.json"
        if not key.exists():
            if self.fetched >= 240:
                return []
            time.sleep(0.3)
            write(key, price_chart(day-3600, 27, "1h"))
            self.fetched += 1
        return sorted({(x["timestamp"], x["price"]) for x in read(key)})


def price_day(trades, day, daily, hourly):
    if not trades or not any(trades.values()):
        return 0, False
    amount = sum(trades.values())/1e18
    reference = amount*daily[day] if day in daily else None
    if reference is not None and not 90 <= reference <= 110:
        return reference, reference >= THRESHOLD
    series = hourly(day)
    times = [t for t, _ in series]
    estimate = low = high = 0.0
    for stamp, wei in trades.items():
        if not wei:
            continue
        i = bisect_left(times, stamp)
        if i < len(times) and times[i] == stamp:
            t0, p0 = series[i]
            t1, p1 = t0, p0
        elif 0 < i < len(times) and times[i]-times[i-1] <= 4500:
            t0, p0 = series[i-1]
            t1, p1 = series[i]
        else:
            return reference, None
        qty = wei/1e18
        price = p0 if t0 == t1 else p0+(p1-p0)*(stamp-t0)/(t1-t0)
        estimate += qty*price
        low += qty*min(p0, p1)
        high += qty*max(p0, p1)
    return estimate, (low >= THRESHOLD) if (low >= THRESHOLD or high < THRESHOLD) else None


def daily_swap_states(swaps, daily, hourly):
    trades = defaultdict(lambda: defaultdict(int))
    for _, stamp, _, _, wei in swaps:
        trades[stamp//DAY*DAY][stamp] += int(wei)
    return {day: price_day(rows, day, daily, hourly) for day, rows in trades.items()}


def duration(states):
    entry = [states.get(day, (0, False))[1] for day in range(START, ENTRY, DAY)]
    if True not in entry:
        return {"status": "unresolved_entry" if None in entry else "no_qualifying_entry_day"}
    following = [states.get(day, (0, False))[1] for day in range(ENTRY, END, DAY)]
    if None in following:
        return {"status": "unresolved_followup"}
    streak = 0
    for i, qualifies in enumerate(following, 1):
        streak = 0 if qualifies else streak+1
        if streak == 30:
            return {"status": "eligible", "duration_days": i, "event": True,
                    "later_100_day": any(following[i:])}
    return {"status": "eligible", "duration_days": len(following), "event": False, "later_100_day": False}


def overlap_controls(daily, hourly):
    """Use independent saved GeckoTerminal candles; pick nearest below/above in six pools."""
    path = OUT / "ohlcv_controls.json"
    if path.exists():
        return read(path)
    from Crypto.Hash import keccak
    factory, weth = EVMS["ethereum"]
    init_hash = bytes.fromhex("96e8ac4277198ff8b6f785478aa9a39f403cb768dd02cbee326c3e7da348845f")
    digest = lambda s: keccak.new(digest_bits=256, data=s).digest()
    controls = []
    for p in sorted((CACHE / "pool_duration_gecko").glob("2026-11-15_eth_*.json")):
        j = read(p).get("body") or {}
        base, quote = (j.get("meta", {}).get(col, {}).get("address", "") for col in ("base", "quote"))
        if weth not in (base, quote) or len(base) != 42 or len(quote) != 42:
            continue
        a, b = sorted((base, quote))
        pair = "0x" + digest(b"\xff" + bytes.fromhex(factory[2:]) +
                             digest(bytes.fromhex(a[2:]+b[2:])) + init_hash)[-20:].hex()
        if pair != p.stem.split("_")[-1]:
            continue
        candles = j.get("data", {}).get("attributes", {}).get("ohlcv_list", [])
        below = [r for r in candles if START <= r[0] < END and 90 <= r[5] < 100]
        above = [r for r in candles if START <= r[0] < END and 100 <= r[5] <= 110]
        if not below or not above:
            continue
        controls.append((pair, int(b == weth), max(below, key=lambda r: r[5]), min(above, key=lambda r: r[5])))
    call, state, quota = etherscan()
    if not call or quota["creditsAvailable"] < 10000:
        raise RuntimeError(f"Cannot verify Etherscan allocation ({state}) for overlap check.")

    def get(params):
        state, data = call(params)
        if state in ("http_429", "rate_limit", "http_402", "http_403"):
            raise RuntimeError(f"Stopped overlap checks on provider response: {state}")
        return state, data

    checks = []
    for pool, side, below, above in controls[:6]:
        for candle in (below, above):
            day, gecko = candle[0], candle[5]
            a, b = (log_block("ethereum", t) for t in (day, day+DAY))
            out = {"pool": pool, "day": datetime.fromtimestamp(day, timezone.utc).date().isoformat(),
                   "gecko_usd": gecko}
            if a is None or b is None:
                out["status"] = "boundary_unknown"
            else:
                try:
                    logs, _ = block_scan(get, {"pool": pool, "weth_side": side, "creation_block": a+1}, a+1, b)
                    if any(not day <= log[1] < day+DAY for log in logs):
                        raise ValueError("logs do not match the verified UTC day")
                    estimate, qualifies = daily_swap_states(logs, daily, hourly).get(day, (0, False))
                    agreement = None if qualifies is None else qualifies == (gecko >= THRESHOLD)
                    out.update(status="covered", swaps=len(logs), estimate_usd=estimate,
                               qualified=qualifies, agrees=agreement)
                except (ValueError, KeyError, IndexError, AssertionError):
                    out["status"] = "scan_unverified"
            checks.append(out)
    write(path, checks)
    return checks


def main():
    design = read(OUT / "design.json")
    tokens = design["token_ids"]
    records = [read(OUT / "logs" / f"{t.split(':')[1]}.json.gz") for t in tokens]
    daily = day_prices()
    hourly = Hourly()
    checks = overlap_controls(daily, hourly)
    rows, prices = [], {}
    for token, raw in zip(tokens, records, strict=True):
        assert raw["token_id"] == token
        record = {"token_id": token, "pool": (raw.get("pair") or {}).get("pool"),
                  "collection_status": raw["status"]}
        if raw["status"] != "covered":
            record.update(status=raw["status"], reason=raw.get("reason"))
        else:
            states = daily_swap_states(raw["swaps"], daily, hourly)
            prices[token] = states
            record.update(duration(states), swaps=len(raw["swaps"]),
                          unknown_price_days=sum(qualifies is None for _, qualifies in states.values()))
        rows.append(record)
    eligible = [r for r in rows if r["status"] == "eligible"]
    events = sum(r["event"] for r in eligible)
    compared = [c for c in checks if c.get("agrees") is not None]
    controls_pass = (len({c["pool"] for c in compared}) >= 3 and all(c["agrees"] for c in compared)
                     and {c["qualified"] for c in compared} == {True, False})
    report = {"population": "Direct WETH pairs in Ethereum Uniswap V2 for a fresh October-cohort sample",
              "sampled": len(rows), "n_frame": design["n_frame"], "prior_excluded": design["n_prior_excluded"],
              "block_bounds": read(OUT / "bounds.json"),
              "daily_prices": len(daily), "hourly_price_requests": hourly.fetched,
              "pool_counts": dict(Counter(r["collection_status"] for r in rows)),
              "eligibility_counts": dict(Counter(r["status"] for r in rows)),
              "n_reference_days_compared": len(compared), "reference_gate_passed": controls_pass,
              "eligible": len(eligible), "events": events, "later_100_day": sum(r["later_100_day"] for r in eligible),
              "censored": len(eligible)-events, "curve_reported": False, "median_days": None}
    write(OUT / "duration_rows.json", rows)
    write(OUT / "valued_swap_days.json.gz", prices)
    if controls_pass and len(eligible) >= 20 and events >= 5:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from lifelines import KaplanMeierFitter
        from lifelines.plotting import add_at_risk_counts
        frame = pd.DataFrame(eligible)
        km = KaplanMeierFitter(label="Eligible Ethereum Uniswap V2/WETH pools").fit(frame.duration_days, frame.event)
        last = len(range(ENTRY, END, DAY))
        report.update(curve_reported=True,
                      median_days=float(km.median_survival_time_) if math.isfinite(km.median_survival_time_) else None,
                      no_spell_at_end=float(km.predict(last)),
                      no_spell_ci=km.confidence_interval_.iloc[-1].to_list())
        km.survival_function_.join(km.confidence_interval_).to_csv(OUT / "duration_curve.csv")
        ax = km.plot_survival_function()
        ax.set(xlabel="Days after October 15, 2024 (UTC)", ylabel="Share without a confirmed spell",
               title="Time to 30 days below $100/day in observed pools")
        add_at_risk_counts(km, ax=ax)
        plt.tight_layout()
        plt.savefig(OUT / "duration_curve.png", dpi=180, bbox_inches="tight")
        plt.close()
    write(OUT / "duration_summary.json", report)
    print(report)


if __name__ == "__main__":
    main()
