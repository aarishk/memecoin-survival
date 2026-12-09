"""Secondary analyses A1-A6 for the October Ethereum pool study, as registered in
october-persistence/preregistration.md (hashes in prereg_sha256.txt). Reads the frozen
october-duration evidence read-only and writes only to october-persistence/."""
from collections import Counter
import math

import numpy as np

from analyze_october_duration import duration
from collect_october_duration import DAY, END, ENTRY, START, HERE, read, write
from controls import epoch

SRC = HERE / "october-duration"
OUT = HERE / "october-persistence"
FOLLOW = range(ENTRY, END, DAY)
N_FOLLOW = len(FOLLOW)  # 762
SPELLS = (14, 30, 60)
AT_RISK_DAYS = (0, 90, 180, 365, 540, 762)
WINDOW = (epoch("2024-12-16"), epoch("2025-01-16"))  # Dec 16, 2024 - Jan 15, 2025 inclusive
MIN_ELIGIBLE, MIN_EVENTS = 20, 5


def original(day, value):
    return value[1]


def load():
    rows = read(SRC / "duration_rows.json")
    valued = read(SRC / "valued_swap_days.json.gz")
    pools = {}
    for r in rows:
        if r["collection_status"] != "covered":
            continue
        token = r["token_id"]
        swaps = read(SRC / "logs" / f"{token.split(':')[1]}.json.gz")["swaps"]
        pools[token] = {
            "row": r,
            "states": {int(k): (v[0], v[1]) for k, v in valued[token].items()},
            "counts": Counter(stamp // DAY * DAY for _, stamp, _, _, wei in swaps if int(wei) > 0),
            "swap_days": sorted({stamp // DAY * DAY for _, stamp, *_ in swaps}),
        }
    return rows, pools


def signal(states, classify):
    return lambda day: classify(day, states[day]) if day in states else False


def endpoint(states, spell=30, classify=original):
    """Same rule as analyze_october_duration.duration(), with a configurable spell length."""
    sig = signal(states, classify)
    entry = [sig(d) for d in range(START, ENTRY, DAY)]
    if True not in entry:
        return {"status": "unresolved_entry" if None in entry else "no_qualifying_entry_day"}
    follow = [sig(d) for d in FOLLOW]
    if None in follow:
        return {"status": "unresolved_followup"}
    streak = 0
    for i, q in enumerate(follow, 1):
        streak = 0 if q else streak + 1
        if streak == spell:
            return {"status": "eligible", "duration_days": i, "event": True, "later_100_day": any(follow[i:])}
    return {"status": "eligible", "duration_days": len(follow), "event": False, "later_100_day": False}


def follow_signal(states, classify=original):
    sig = signal(states, classify)
    return [sig(d) for d in FOLLOW]


def km_summary(results):
    """KM median with the CI from inverting the pointwise log(-log) Greenwood band."""
    elig = [r for r in results if r["status"] == "eligible"]
    events = sum(r["event"] for r in elig)
    out = {"eligible": len(elig), "events": events, "censored": len(elig) - events,
           "at_risk": {str(t): sum(r["duration_days"] >= t for r in elig) for t in AT_RISK_DAYS},
           "curve_reported": len(elig) >= MIN_ELIGIBLE and events >= MIN_EVENTS}
    if not out["curve_reported"]:
        return out
    from lifelines import KaplanMeierFitter
    from lifelines.utils import median_survival_times
    km = KaplanMeierFitter().fit([r["duration_days"] for r in elig], [r["event"] for r in elig])
    ci = median_survival_times(km.confidence_interval_).iloc[0].tolist()
    finite = lambda x: float(x) if math.isfinite(x) else None
    out.update(median_days=finite(km.median_survival_time_), median_ci=[finite(x) for x in ci],
               no_spell_at_end=float(km.predict(N_FOLLOW)))
    return out


def a1_bounds(pools):
    upper = lambda d, v: True if v[1] is None else v[1]
    lower = lambda d, v: False if v[1] is None else v[1]
    per_pool, resolved = {}, {}
    for token, p in pools.items():
        hi = duration({d: (v[0], upper(d, v)) for d, v in p["states"].items()})
        lo = duration({d: (v[0], lower(d, v)) for d, v in p["states"].items()})
        per_pool[token] = {"upper": hi, "lower": lo}
        if p["row"]["status"] == "unresolved_followup" and hi == lo:
            resolved[token] = hi
    primary = [p["row"] for p in pools.values() if p["row"]["status"] == "eligible"]
    unresolved = [t for t, p in pools.items() if p["row"]["status"] == "unresolved_followup"]
    return {
        "unresolved_pools": len(unresolved),
        "resolved_pools": len(resolved),
        "resolved_outcomes": [{"pool": pools[t]["row"]["pool"], **r} for t, r in resolved.items()],
        "unresolved_remaining": [{"pool": pools[t]["row"]["pool"], **per_pool[t]}
                                 for t in unresolved if t not in resolved],
        "km_primary_24": km_summary(primary),
        "km_primary_plus_resolved": km_summary(primary + list(resolved.values())),
        "km_lower_all": km_summary([v["lower"] for v in per_pool.values()]),
        "km_upper_all": km_summary([v["upper"] for v in per_pool.values()]),
    }


def a2_thresholds(pools, thresholds=(95, 100, 105), band=0.02):
    out = {}
    for t in thresholds:
        cls = (lambda T: lambda d, v: None if v[0] is None else v[0] >= T)(t)
        res = {tok: endpoint(p["states"], 30, cls) for tok, p in pools.items()}
        near = sum(1 for tok, r in res.items() if r["status"] == "eligible"
                   for usd, _ in pools[tok]["states"].values() if usd and abs(usd - t) <= band * t)
        out[str(t)] = {**km_summary(list(res.values())), "status_counts": dict(Counter(r["status"] for r in res.values())),
                       "swap_days_within_2pct_in_eligible": near}
    return out


def a3_two_swaps(pools, min_swaps=2):
    out = {}
    for spell in SPELLS:
        res = []
        for p in pools.values():
            cls = (lambda c: lambda d, v: v[1] if not v[1] else c[d] >= min_swaps)(p["counts"])
            res.append(endpoint(p["states"], spell, cls))
        out[str(spell)] = {**km_summary(res), "status_counts": dict(Counter(r["status"] for r in res))}
    return out


def primary_spells(pools):
    return {str(s): km_summary([endpoint(p["states"], s) for p in pools.values()]) for s in SPELLS}


def recurrence(follow, c):
    """First return R after confirmation day c, then gap time G to the next confirmed 30-day spell."""
    after = [i for i in range(c + 1, N_FOLLOW + 1) if follow[i - 1]]
    if not after:
        return None
    r, streak = after[0], 0
    for n in range(r + 1, N_FOLLOW + 1):
        streak = 0 if follow[n - 1] else streak + 1
        if streak == 30:
            return {"return_day": r, "return_gap": r - c, "gap_time": n - r, "gap_event": True}
    return {"return_day": r, "return_gap": r - c, "gap_time": N_FOLLOW - r, "gap_event": False}


def a4_recurrence(pools):
    rows = []
    for p in pools.values():
        r = p["row"]
        if r["status"] == "eligible" and r["event"]:
            rec = recurrence(follow_signal(p["states"]), r["duration_days"])
            rows.append({"pool": r["pool"], "confirmation_day": r["duration_days"], **(rec or {"return_day": None})})
    gaps = [x["return_gap"] for x in rows if x.get("return_gap") is not None]
    rec = [x for x in rows if x.get("gap_time") is not None]
    gap_km = km_summary([{"status": "eligible", "duration_days": x["gap_time"], "event": x["gap_event"]} for x in rec])
    gap_km.pop("at_risk")
    return {"pools_with_event": len(rows), "pools_with_return": len(gaps),
            "return_gap_days": {"median": float(np.median(gaps)), "min": min(gaps), "max": max(gaps),
                                "quartiles": [float(q) for q in np.percentile(gaps, [25, 75])]},
            "gap_time_km": gap_km, "per_pool": rows}


def a5_endpoints(pools):
    def day_no(ts):
        return (ts - ENTRY) // DAY + 1
    table = []
    for p in pools.values():
        r = p["row"]
        if r["status"] != "eligible":
            continue
        follow = follow_signal(p["states"])
        qual = [i for i, q in enumerate(follow, 1) if q]
        last_swap = day_no(p["swap_days"][-1])
        table.append({"pool": r["pool"], "last_swap_day": last_swap,
                      "last_qualifying_day": qual[-1] if qual else None,
                      "first_confirmation_day": r["duration_days"] if r["event"] else None,
                      "quiet_at_cutoff": not any(follow[-30:]),
                      "last_swap_minus_last_qualifying": last_swap - qual[-1] if qual else None})
    gaps = [x["last_swap_minus_last_qualifying"] for x in table if x["last_swap_minus_last_qualifying"] is not None]

    def memechain(population):
        flagged = []
        for tok, p in population.items():
            days = p["swap_days"]
            if any(WINDOW[0] <= d < WINDOW[1] for d in days):
                continue
            later = [d for d in days if d >= WINDOW[1]]
            states = [p["states"][d][1] for d in later]
            flagged.append({"had_swap_before_window": any(d < WINDOW[0] for d in days),
                            "any_swap_after": bool(later), "qualifying_day_after": True in states,
                            "ambiguous_day_after_only": (True not in states) and (None in states)})
        return {"pools": len(population), "flagged_apparently_inactive": len(flagged),
                "flagged_with_swap_before_window": sum(f["had_swap_before_window"] for f in flagged),
                "flagged_later_any_swap": sum(f["any_swap_after"] for f in flagged),
                "flagged_later_qualifying_day": sum(f["qualifying_day_after"] for f in flagged),
                "flagged_later_ambiguous_only": sum(f["ambiguous_day_after_only"] for f in flagged)}

    eligible = {t: p for t, p in pools.items() if p["row"]["status"] == "eligible"}
    return {"table": sorted(table, key=lambda x: x["last_swap_day"]),
            "quiet_at_cutoff": sum(x["quiet_at_cutoff"] for x in table),
            "last_swap_minus_last_qualifying_days": {"median": float(np.median(gaps)), "min": min(gaps),
                                                     "max": max(gaps), "zero": sum(g == 0 for g in gaps)},
            "memechain_style_primary_24": memechain(eligible),
            "memechain_style_all_91": memechain(pools)}


def figures(pools, primary, two_swap, rec):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from lifelines import KaplanMeierFitter

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.8), sharey=True)
    for ax, summary, (title, cls_for) in zip(axes, (primary, two_swap), (
            ("Primary rule (≥$100 day)", lambda p: original),
            ("≥$100 and ≥2 swaps (A3)", lambda p: (lambda c: lambda d, v: v[1] if not v[1] else c[d] >= 2)(p["counts"])))):
        lines = []
        for spell in SPELLS:
            res = [endpoint(p["states"], spell, cls_for(p)) for p in pools.values()]
            el = [r for r in res if r["status"] == "eligible"]
            if len(el) >= MIN_ELIGIBLE and sum(r["event"] for r in el) >= MIN_EVENTS:
                km = KaplanMeierFitter(label=f"{spell}-day spell").fit(
                    [r["duration_days"] for r in el], [r["event"] for r in el])
                km.plot_survival_function(ax=ax, ci_show=spell == 30)
                risk = summary[str(spell)]["at_risk"]
                lines.append(f"{spell:>2}-day at risk: " + "  ".join(f"d{t}={risk[str(t)]}" for t in AT_RISK_DAYS))
        ax.set(title=title, xlabel="Days after Oct 15, 2024 (UTC)", xlim=(0, N_FOLLOW))
        ax.text(0, -0.30, "\n".join(lines), transform=ax.transAxes, fontsize=8, family="monospace", va="top")
    axes[0].set_ylabel("Share of eligible pools without a confirmed spell")
    fig.suptitle("Eligible Ethereum Uniswap V2/WETH pools: time to first confirmed quiet spell "
                 "(one venue; not coin lifetimes)", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "km_spells_primary_vs_two_swaps.png", dpi=170, bbox_inches="tight")
    plt.close(fig)

    elig = sorted((p for p in pools.values() if p["row"]["status"] == "eligible"),
                  key=lambda p: p["row"]["duration_days"])
    grid = np.array([[1.0 if q else 0.0 for q in follow_signal(p["states"])] for p in elig])
    fig, ax = plt.subplots(figsize=(12, 6.5))
    ax.imshow(grid, aspect="auto", cmap="Greys", interpolation="nearest", vmin=0, vmax=1.6,
              extent=(0.5, N_FOLLOW + 0.5, len(elig) - 0.5, -0.5))
    by_pool = {x["pool"]: x for x in rec["per_pool"]}
    for i, p in enumerate(elig):
        r = p["row"]
        if r["event"]:
            ax.plot(r["duration_days"], i, marker="|", color="#c2410c", markersize=12, mew=2)
            x = by_pool.get(r["pool"], {})
            if x.get("gap_event"):
                ax.plot(x["return_day"] + x["gap_time"], i, marker="|", color="#1d4ed8", markersize=12, mew=2)
    ax.set(xlabel="Days after Oct 15, 2024 (UTC); dark = ≥$100 day in this pool",
           ylabel="Eligible pool (sorted by first confirmation)", yticks=[])
    ax.set_title("Daily state per pool. Orange: first confirmed 30-day spell. Blue: next confirmed spell "
                 "after the first return.", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "swimmer_daily_states.png", dpi=170, bbox_inches="tight")
    plt.close(fig)


def main():
    rows, pools = load()
    assert len(rows) == 100 and len(pools) == 91
    results = {
        "registration": (OUT / "prereg_sha256.txt").read_text(),
        "A1_bounds": a1_bounds(pools),
        "A2_thresholds": a2_thresholds(pools),
        "A3_two_swaps": a3_two_swaps(pools),
        "A6_primary_spells": primary_spells(pools),
    }
    results["A4_recurrence"] = a4_recurrence(pools)
    results["A5_endpoints"] = a5_endpoints(pools)
    write(OUT / "persistence_results.json", results)
    figures(pools, results["A6_primary_spells"], results["A3_two_swaps"], results["A4_recurrence"])
    return results


if __name__ == "__main__":
    import json
    out = main()
    out.pop("registration")
    out["A5_endpoints"].pop("table")
    out["A4_recurrence"].pop("per_pool")
    print(json.dumps(out, indent=1, default=str))
