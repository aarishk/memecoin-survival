"""Phase 3 analysis (registered in october-expansion/preregistration.md). Token-level endpoint across direct
Uniswap V2/WETH and V3/WETH venues for the 400 seed-985 tokens, alone and pooled with the 100 seed-984 tokens,
plus the Phase 1 secondary analyses. Ambiguous days use the A1 bounds rule throughout. Reads earlier folders
read-only; writes only to october-expansion/."""
from collections import Counter
import time

import numpy as np

import analyze_october_duration as aod
from analyze_october_duration import daily_swap_states, day_prices
from analyze_october_persistence import (AT_RISK_DAYS, MIN_ELIGIBLE, MIN_EVENTS, N_FOLLOW, SPELLS, WINDOW,
                                         endpoint, km_summary, recurrence)
from analyze_october_venues import token_venues
from collect_october_duration import DAY, ENTRY, HERE, read, write

SRC, VEN, OUT = HERE / "october-duration", HERE / "october-venues", HERE / "october-expansion"
HOURLY_BUDGET = 1500
ORIG = lambda d, v: v[1]


class Hourly:
    """Same cache format and behaviour as analyze_october_duration.Hourly. Reads earlier caches first; new
    requests (at most HOURLY_BUDGET) are written only to october-expansion/hourly."""

    def __init__(self):
        self.dir = OUT / "hourly"
        self.dir.mkdir(exist_ok=True)
        self.fetched = len(list(self.dir.glob("*.json")))

    def __call__(self, day):
        for folder in (SRC / "hourly", VEN / "hourly", self.dir):
            if (folder / f"{day}.json").exists():
                return sorted({(x["timestamp"], x["price"]) for x in read(folder / f"{day}.json")})
        if self.fetched >= HOURLY_BUDGET:
            return []
        time.sleep(0.3)
        write(self.dir / f"{day}.json", aod.price_chart(day - 3600, 27, "1h"))
        self.fetched += 1
        return sorted({(x["timestamp"], x["price"]) for x in read(self.dir / f"{day}.json")})


def phase3_venues():
    out = {}
    for token_id in read(OUT / "design.json")["token_ids"]:
        path = OUT / "tokens" / f"{token_id.split(':')[1]}.json.gz"
        if not path.exists():
            out[token_id] = {"v2": [], "v3": [], "v2_pool": None, "v3_pools": [], "complete": False,
                             "problems": ["not_collected"]}
            continue
        rec, problems = read(path), []
        v2, v2_pool = [], None
        if rec["v2"]["status"] == "covered":
            v2, v2_pool = rec["v2"]["swaps"], rec["v2"]["pair"]["pool"]
        elif rec["v2"]["status"] != "no_pair_event":
            problems.append(f"v2_{rec['v2']['status']}")
        if rec["v3"]["status"] != "ok":
            problems.append(f"v3_discovery_{rec['v3']['status']}")
        v3, pools = [], []
        for p in rec["v3"]["pools"]:
            pools.append({k: p[k] for k in ("pool", "fee", "creation_block", "status")} | {"swaps": len(p.get("swaps", []))})
            if p["status"] == "covered":
                v3.extend(p["swaps"])
            else:
                problems.append(f"v3_{p['status']}_{p.get('reason')}")
        keys = [(s[2], s[3]) for s in v2 + v3]
        assert len(keys) == len(set(keys)), f"duplicate swap identities for {token_id}"
        out[token_id] = {"v2": v2, "v3": v3, "v2_pool": v2_pool, "v3_pools": pools,
                         "complete": not problems, "problems": problems}
    return out


def token_data(v, daily, hourly):
    swaps = v["v2"] + v["v3"]
    v2_wei, v3_wei = sum(int(s[4]) for s in v["v2"]), sum(int(s[4]) for s in v["v3"])
    return {"states": daily_swap_states(swaps, daily, hourly) if swaps else {},
            "v2_states": daily_swap_states(v["v2"], daily, hourly) if v["v2"] else {},
            "has_v2": v["v2_pool"] is not None,
            "counts": Counter(stamp // DAY * DAY for _, stamp, _, _, wei in swaps if int(wei) > 0),
            "swap_days": sorted({stamp // DAY * DAY for _, stamp, *_ in swaps}),
            "v3_pools": len(v["v3_pools"]),
            "v3_share": v3_wei / (v2_wei + v3_wei) if v2_wei + v3_wei else None}


def bounded(states, spell, cls):
    hi = endpoint(states, spell, lambda d, v: True if cls(d, v) is None else cls(d, v))
    lo = endpoint(states, spell, lambda d, v: False if cls(d, v) is None else cls(d, v))
    return hi if hi == lo else None


def km_bounded(pop, spell, cls_for, states_key="states", only=lambda t: True):
    results = [bounded(t[states_key], spell, cls_for(t)) for t in pop.values() if only(t)]
    out = km_summary([r for r in results if r is not None])
    out["unresolved"] = sum(r is None for r in results)
    return out


def two_swaps(t):
    return lambda d, v, c=t["counts"]: v[1] if not v[1] else c[d] >= 2


def threshold(T):
    return lambda t: (lambda d, v: None if v[0] is None else v[0] >= T)


def recurrence_summary(rows):
    gaps = [x["return_gap"] for x in rows if x and x.get("return_gap") is not None]
    rec = [x for x in rows if x and x.get("gap_time") is not None]
    km = km_summary([{"status": "eligible", "duration_days": x["gap_time"], "event": x["gap_event"]} for x in rec])
    km.pop("at_risk")
    return {"with_event": len(rows), "with_return": len(gaps),
            "return_gap_days": {"median": float(np.median(gaps)), "quartiles": [float(q) for q in np.percentile(gaps, [25, 75])],
                                "min": min(gaps), "max": max(gaps)} if gaps else None,
            "next_spell_gap_km": km}


def analyse(pop):
    """All registered analyses on one population of complete tokens."""
    primary = {tok: bounded(t["states"], 30, ORIG) for tok, t in pop.items()}
    eligible = {tok: r for tok, r in primary.items() if r and r["status"] == "eligible"}
    out = {"tokens": len(pop), "primary_unresolved": sum(r is None for r in primary.values()),
           "primary_30": km_summary([r for r in primary.values() if r]),
           "spells": {str(s): km_bounded(pop, s, lambda t: ORIG) for s in SPELLS},
           "two_swaps": {str(s): km_bounded(pop, s, two_swaps) for s in SPELLS},
           "thresholds": {str(T): km_bounded(pop, 30, threshold(T)) for T in (95, 100, 105)},
           "v2_only_30": km_bounded(pop, 30, lambda t: ORIG, "v2_states", lambda t: t["has_v2"])}
    for T in (95, 100, 105):
        out["thresholds"][str(T)]["swap_days_within_2pct_in_eligible"] = sum(
            1 for tok in eligible for usd, _ in pop[tok]["states"].values() if usd and abs(usd - T) <= 0.02 * T)
    paired = Counter()
    for tok, t in pop.items():
        a = bounded(t["v2_states"], 30, ORIG) if t["has_v2"] else None
        b = primary[tok]
        ae, be = bool(a and a["status"] == "eligible"), bool(b and b["status"] == "eligible")
        if ae and be:
            d = b["duration_days"] - a["duration_days"]
            paired["later" if d > 0 else "same" if d == 0 else "earlier"] += 1
        elif be:
            paired["eligible_only_with_v3"] += 1
        elif ae:
            paired["eligible_only_v2"] += 1
    out["paired_v2_vs_v2v3"] = dict(paired)

    # A4 and A5 under both bounds for ambiguous days (they agree on the first event by construction).
    for name, fill in (("lower", False), ("upper", True)):
        rows, table = [], []
        for tok, r in eligible.items():
            st = pop[tok]["states"]
            follow = [(fill if st[d][1] is None else st[d][1]) if d in st else False
                      for d in range(ENTRY, ENTRY + N_FOLLOW * DAY, DAY)]
            if r["event"]:
                rows.append(recurrence(follow, r["duration_days"]))
            qual = [i for i, q in enumerate(follow, 1) if q]
            last_swap = (pop[tok]["swap_days"][-1] - ENTRY) // DAY + 1
            table.append({"quiet_at_cutoff": not any(follow[-30:]),
                          "gap": last_swap - qual[-1] if qual else None})
        gaps = [x["gap"] for x in table if x["gap"] is not None]
        out[f"recurrence_{name}"] = recurrence_summary(rows)
        out[f"endpoints_{name}"] = {"eligible": len(table), "quiet_at_cutoff": sum(x["quiet_at_cutoff"] for x in table),
                                    "last_swap_minus_last_qualifying": {"median": float(np.median(gaps)), "min": min(gaps),
                                                                        "max": max(gaps), "zero": sum(g == 0 for g in gaps)}}

    def memechain(tokens):
        res = Counter()
        for tok in tokens:
            t = pop[tok]
            if any(WINDOW[0] <= d < WINDOW[1] for d in t["swap_days"]):
                continue
            later = [d for d in t["swap_days"] if d >= WINDOW[1]]
            q = [t["states"][d][1] for d in later]
            prior = any(d < WINDOW[0] for d in t["swap_days"])
            res["flagged"] += 1
            res["later_any_swap"] += bool(later)
            res["later_qualifying_day"] += True in q
            res["later_ambiguous_only"] += (True not in q) and (None in q)
            if prior:  # same split as Phase 1 (not registered there; reported for continuity)
                res["prior_active_flagged"] += 1
                res["prior_active_later_any_swap"] += bool(later)
                res["prior_active_later_qualifying_day"] += True in q
        return dict(res)

    out["memechain_style_eligible"] = memechain(eligible)
    out["memechain_style_all"] = memechain(pop)
    shares = [t["v3_share"] for t in pop.values() if t["v3_share"] is not None]
    out["v3"] = {"tokens_with_v3_pool": sum(t["v3_pools"] > 0 for t in pop.values()),
                 "tokens_with_swaps": len(shares), "v3_share_zero": sum(s == 0 for s in shares),
                 "v3_share_over_half": sum(s > 0.5 for s in shares),
                 "v3_share_median": float(np.median(shares)) if shares else None}
    return out, eligible


def figures(pooled, phase3):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from lifelines import KaplanMeierFitter

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.8), sharey=True)
    for ax, (title, pop) in zip(axes, (("Pooled sample (seed 984 + 985)", pooled), ("Phase 3 sample only (seed 985)", phase3))):
        lines = []
        for spell in SPELLS:
            res = [r for r in (bounded(t["states"], spell, ORIG) for t in pop.values()) if r and r["status"] == "eligible"]
            if len(res) >= MIN_ELIGIBLE and sum(r["event"] for r in res) >= MIN_EVENTS:
                KaplanMeierFitter(label=f"{spell}-day spell").fit(
                    [r["duration_days"] for r in res], [r["event"] for r in res]).plot_survival_function(ax=ax, ci_show=spell == 30)
                risk = km_summary(res)["at_risk"]
                lines.append(f"{spell:>2}-day at risk: " + "  ".join(f"d{t}={risk[str(t)]}" for t in AT_RISK_DAYS))
        ax.set(title=title, xlabel="Days after Oct 15, 2024 (UTC)", xlim=(0, N_FOLLOW))
        ax.text(0, -0.30, "\n".join(lines), transform=ax.transAxes, fontsize=8, family="monospace", va="top")
    axes[0].set_ylabel("Share of eligible tokens without a confirmed spell")
    fig.suptitle("Ethereum October-cohort tokens: time to first confirmed quiet spell across Uniswap V2+V3 WETH venues "
                 "(not coin lifetimes)", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "km_spells_v2v3.png", dpi=170, bbox_inches="tight")
    plt.close(fig)


def main():
    daily, hourly = day_prices(), Hourly()
    seed984 = token_venues()
    phase3 = phase3_venues()
    data = {tok: token_data(v, daily, hourly) for tok, v in {**seed984, **phase3}.items() if v["complete"]}
    incomplete = {tok: v["problems"] for tok, v in {**seed984, **phase3}.items() if not v["complete"]}
    pop984 = {t: data[t] for t in seed984 if t in data}
    pop985 = {t: data[t] for t in phase3 if t in data}
    check, _ = analyse(pop984)
    prior = read(VEN / "venues_results.json")
    for key, mine in (("km_v2_v3_resolved", check["primary_30"]), ("km_v2_only_resolved", check["v2_only_30"])):
        for k in ("eligible", "events", "censored", "median_days", "median_ci"):
            assert mine[k] == prior[key][k], f"seed-984 subset does not reproduce Phase 2 {key}.{k}"
    res985, _ = analyse(pop985)
    pooled, _ = analyse({**pop984, **pop985})
    results = {"registration": (OUT / "prereg_sha256.txt").read_text(),
               "phase2_reproduced_on_seed984_subset": True,
               "tokens_complete": {"seed984": len(pop984), "seed985": len(pop985)},
               "incomplete": incomplete, "new_hourly_requests": hourly.fetched,
               "phase3_alone": res985, "pooled": pooled}
    write(OUT / "expansion_results.json", results)
    figures({**pop984, **pop985}, pop985)
    return results


if __name__ == "__main__":
    import json
    out = main()
    out.pop("registration")
    print(json.dumps(out, indent=1, default=str))
