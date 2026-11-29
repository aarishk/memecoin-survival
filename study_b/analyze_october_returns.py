"""Study B — Phase 4 offline analysis (registered in october-returns/preregistration.md).

Measures daily active share (R1), post-first-spell return persistence (R2), single-trade
concentration on return days vs. pre-spell benchmarks (R3), and what entry eligibility
selected among the 300 non-eligible complete tokens (R4).

No network calls; reads october-duration/, october-venues/, and october-expansion/
read-only; writes only to october-returns/ without overwriting existing files.
"""
from collections import defaultdict
import csv
import json
from pathlib import Path
import sys

import numpy as np

SV = Path(__file__).resolve().parent
if str(SV) not in sys.path:
    sys.path.insert(0, str(SV))

import analyze_october_expansion as ae
from analyze_october_duration import day_prices
from analyze_october_persistence import N_FOLLOW, km_summary
from analyze_october_venues import token_venues
from collect_october_duration import DAY, ENTRY, HERE, write

OUT = HERE / "october-returns"
MILESTONES = (30, 90, 180, 270, 365, 540, 730, 762)


def _no_network(*args, **kwargs):
    raise RuntimeError("network disabled in Phase 4 offline analysis")


def disable_network():
    ae.aod.price_chart = _no_network
    ae.HOURLY_BUDGET = 0


def follow_bools(states, fill):
    """Length-762 list of bools for days 1..762, filling ambiguous (None) with `fill`."""
    out = []
    for i in range(N_FOLLOW):
        day = ENTRY + i * DAY
        if day not in states:
            out.append(False)
        else:
            q = states[day][1]
            out.append(fill if q is None else bool(q))
    return out


def active_30_series(follow):
    """Boolean list of length len(follow): True on day d (1-indexed) iff any True in [max(1, d-29), d]."""
    out = []
    last_true = -10**9
    for idx, q in enumerate(follow):
        if q:
            last_true = idx
        out.append((idx - last_true) < 30)
    return out


def return_episodes(follow, c):
    """Walk days c+1 .. len(follow) starting in 'quiet' state after confirmation day c."""
    episodes = []
    in_ep = False
    ep_start = None
    ep_qual = 0
    streak = 0
    n_days = len(follow)
    for d in range(c + 1, n_days + 1):
        q = follow[d - 1]
        if not in_ep:
            if q:
                in_ep = True
                ep_start = d
                ep_qual = 1
                streak = 0
        else:
            if q:
                ep_qual += 1
                streak = 0
            else:
                streak += 1
                if streak == 30:
                    active_end = d - 30
                    episodes.append({
                        "start_day": ep_start,
                        "confirm_quiet_day": d,
                        "active_span_days": active_end - ep_start + 1,
                        "qual_days": ep_qual,
                        "censored": False,
                    })
                    in_ep = False
                    ep_start = None
                    ep_qual = 0
                    streak = 0
    if in_ep:
        episodes.append({
            "start_day": ep_start,
            "confirm_quiet_day": None,
            "active_span_days": n_days - ep_start + 1,
            "qual_days": ep_qual,
            "censored": True,
        })
    return episodes


def day_trade_stats(swaps):
    """Map UTC day epoch -> (n_swaps, top_swap_share) for nonzero-WETH swaps."""
    by_day = defaultdict(list)
    for _, stamp, _, _, wei in swaps:
        w = int(wei)
        if w > 0:
            by_day[stamp // DAY * DAY].append(w)
    out = {}
    for day, ws in by_day.items():
        total = sum(ws)
        out[day] = (len(ws), max(ws) / total)
    return out


def _quantiles(vals):
    if not vals:
        return None
    arr = np.asarray(vals, dtype=float)
    q25, q50, q75 = np.percentile(arr, [25, 50, 75])
    return {
        "n": int(len(arr)),
        "median": float(q50),
        "iqr": [float(q25), float(q75)],
        "min": float(arr.min()),
        "max": float(arr.max()),
        "mean": float(arr.mean()),
    }


def summarize_concentration(day_records):
    """Summarize pooled day-level and per-token single-trade concentration.

    day_records: list of (token_id, n_swaps, top_swap_share)
    """
    if not day_records:
        return {"n_days": 0, "n_tokens": 0}
    swaps = np.asarray([r[1] for r in day_records], dtype=float)
    shares = np.asarray([r[2] for r in day_records], dtype=float)
    by_tok = defaultdict(list)
    for tok, ns, ts in day_records:
        by_tok[tok].append((ns, ts))
    tok_one = [float(np.mean([x[0] == 1 for x in vs])) for vs in by_tok.values()]
    tok_le2 = [float(np.mean([x[0] <= 2 for x in vs])) for vs in by_tok.values()]
    tok_top = [float(np.mean([x[1] for x in vs])) for vs in by_tok.values()]
    tok_top80 = [float(np.mean([x[1] >= 0.80 for x in vs])) for vs in by_tok.values()]
    return {
        "n_days": int(len(day_records)),
        "n_tokens": int(len(by_tok)),
        "pooled_days": {
            "share_one_swap": float(np.mean(swaps == 1)),
            "share_le_two_swaps": float(np.mean(swaps <= 2)),
            "swaps_median": float(np.median(swaps)),
            "swaps_iqr": [float(x) for x in np.percentile(swaps, [25, 75])],
            "top_share_median": float(np.median(shares)),
            "top_share_iqr": [float(x) for x in np.percentile(shares, [25, 75])],
            "share_top_ge_80pct": float(np.mean(shares >= 0.80)),
        },
        "per_token_mean": {
            "share_one_swap": _quantiles(tok_one),
            "share_le_two_swaps": _quantiles(tok_le2),
            "top_share": _quantiles(tok_top),
            "share_top_ge_80pct": _quantiles(tok_top80),
        },
    }


def non_eligible_partition(non_elig_tokens, fill):
    """R4: mutually exclusive partition of the 300 non-eligible complete tokens."""
    no_pool = 0
    pool_zero_swaps = 0
    swaps_no_qual = 0
    followup_qual_counts = []
    for tok, item in non_elig_tokens.items():
        has_pool = (item["v2_pool"] is not None) or (len(item["v3_pools"]) > 0)
        if not has_pool:
            no_pool += 1
            continue
        if not item["has_swaps"]:
            pool_zero_swaps += 1
            continue
        follow = follow_bools(item["states"], fill)
        q_days = sum(follow)
        if q_days == 0:
            swaps_no_qual += 1
        else:
            followup_qual_counts.append(q_days)
    total = no_pool + pool_zero_swaps + swaps_no_qual + len(followup_qual_counts)
    assert total == len(non_elig_tokens)
    return {
        "total_non_eligible": total,
        "no_v2_or_v3_pool": no_pool,
        "pool_zero_swaps": pool_zero_swaps,
        "swaps_no_followup_100_day": swaps_no_qual,
        "followup_100_day_tokens": len(followup_qual_counts),
        "followup_100_day_counts": _quantiles(followup_qual_counts),
    }


def run_bound(eligible_items, non_elig_items, fill):
    """Run R1-R4 under one ambiguity bound (fill=False for lower, fill=True for upper)."""
    n_elig = len(eligible_items)
    act_mat = np.zeros((n_elig, N_FOLLOW), dtype=bool)
    qual_mat = np.zeros((n_elig, N_FOLLOW), dtype=bool)

    post_qual_counts_ret = []
    post_qual_shares_ret = []
    post_act_shares_ret = []
    post_act_shares_all_ev = []
    ep_counts_ret = []
    first_ep_quals = []
    first_ep_spans = []
    all_ep_quals = []
    all_ep_spans = []
    n_events = 0
    n_returning = 0

    rec_post_all = []
    rec_first_ret = []
    rec_bench_pre_event = []
    rec_bench_censored = []

    for idx, (tok, item) in enumerate(eligible_items.items()):
        follow = follow_bools(item["states"], fill)
        act = active_30_series(follow)
        qual_mat[idx] = follow
        act_mat[idx] = act
        tstats = item["trade_stats"]
        r = item["primary"]

        if r["event"]:
            n_events += 1
            c = r["duration_days"]
            # Benchmark pre-spell qualifying days: 1 <= d < c
            for d in range(1, c):
                if follow[d - 1]:
                    day_ts = ENTRY + (d - 1) * DAY
                    ns, ts = tstats[day_ts]
                    rec_bench_pre_event.append((tok, ns, ts))
            post_follow = follow[c:]  # days c+1 .. 762
            post_act = act[c:]
            L = len(post_follow)
            pq = sum(post_follow)
            post_act_shares_all_ev.append(sum(post_act) / L if L else 0.0)
            if pq > 0:
                n_returning += 1
                post_qual_counts_ret.append(pq)
                post_qual_shares_ret.append(pq / L)
                post_act_shares_ret.append(sum(post_act) / L)
                eps = return_episodes(follow, c)
                ep_counts_ret.append(len(eps))
                first_ep_quals.append(eps[0]["qual_days"])
                first_ep_spans.append(eps[0]["active_span_days"])
                for ep in eps:
                    all_ep_quals.append(ep["qual_days"])
                    all_ep_spans.append(ep["active_span_days"])
                first_ret_seen = False
                for d in range(c + 1, N_FOLLOW + 1):
                    if follow[d - 1]:
                        day_ts = ENTRY + (d - 1) * DAY
                        ns, ts = tstats[day_ts]
                        rec_post_all.append((tok, ns, ts))
                        if not first_ret_seen:
                            rec_first_ret.append((tok, ns, ts))
                            first_ret_seen = True
        else:
            # Censored at day 762: all follow-up qualifying days go to censored benchmark
            for d in range(1, N_FOLLOW + 1):
                if follow[d - 1]:
                    day_ts = ENTRY + (d - 1) * DAY
                    ns, ts = tstats[day_ts]
                    rec_bench_censored.append((tok, ns, ts))

    daily_active_share = act_mat.mean(axis=0).tolist()
    daily_qual_share = qual_mat.mean(axis=0).tolist()
    milestones = {
        str(d): {
            "active_30_count": int(act_mat[:, d - 1].sum()),
            "active_30_share": float(daily_active_share[d - 1]),
            "qualifying_count": int(qual_mat[:, d - 1].sum()),
            "qualifying_share": float(daily_qual_share[d - 1]),
        }
        for d in MILESTONES
    }

    r2 = {
        "events": n_events,
        "returning": n_returning,
        "no_return": n_events - n_returning,
        "post_qual_days_returning": _quantiles(post_qual_counts_ret),
        "post_qual_day_buckets_returning": {
            "eq_1": sum(x == 1 for x in post_qual_counts_ret),
            "2_to_5": sum(2 <= x <= 5 for x in post_qual_counts_ret),
            "6_to_29": sum(6 <= x <= 29 for x in post_qual_counts_ret),
            "ge_30": sum(x >= 30 for x in post_qual_counts_ret),
        },
        "post_qual_share_returning": _quantiles(post_qual_shares_ret),
        "post_active_30_share_returning": _quantiles(post_act_shares_ret),
        "post_active_30_share_all_events": _quantiles(post_act_shares_all_ev),
        "return_episodes_returning": {
            "total_episodes": int(len(all_ep_quals)),
            "episode_count_dist": _quantiles(ep_counts_ret),
            "episode_count_buckets": {
                "eq_1": sum(x == 1 for x in ep_counts_ret),
                "eq_2": sum(x == 2 for x in ep_counts_ret),
                "ge_3": sum(x >= 3 for x in ep_counts_ret),
            },
            "first_episode_qual_days": _quantiles(first_ep_quals),
            "first_episode_span_days": _quantiles(first_ep_spans),
            "first_episode_single_qual_day_share": float(np.mean([x == 1 for x in first_ep_quals])),
            "all_episodes_qual_days": _quantiles(all_ep_quals),
            "all_episodes_span_days": _quantiles(all_ep_spans),
            "all_episodes_single_qual_day_share": float(np.mean([x == 1 for x in all_ep_quals])),
        },
    }

    r3 = {
        "post_spell_all": summarize_concentration(rec_post_all),
        "first_return_day": summarize_concentration(rec_first_ret),
        "benchmark_combined": summarize_concentration(rec_bench_pre_event + rec_bench_censored),
        "benchmark_pre_spell_event": summarize_concentration(rec_bench_pre_event),
        "benchmark_censored": summarize_concentration(rec_bench_censored),
    }

    r4 = non_eligible_partition(non_elig_items, fill)
    return {
        "R1_milestones": milestones,
        "R2_persistence": r2,
        "R3_concentration": r3,
        "R4_non_eligible": r4,
    }, {
        "daily_active_share": daily_active_share,
        "daily_qual_share": daily_qual_share,
        "post_qual_counts_ret": post_qual_counts_ret,
    }


def make_figures(res_lo, aux_lo, res_hi, aux_hi):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    p1 = OUT / "daily_active_share.png"
    p2 = OUT / "return_blips_summary.png"
    for p in (p1, p2):
        if p.exists():
            raise FileExistsError(p)

    days = np.arange(1, N_FOLLOW + 1)
    fig, ax = plt.subplots(figsize=(11, 5.2))
    lo_act = np.asarray(aux_lo["daily_active_share"]) * 100
    hi_act = np.asarray(aux_hi["daily_active_share"]) * 100
    lo_q = np.asarray(aux_lo["daily_qual_share"]) * 100
    hi_q = np.asarray(aux_hi["daily_qual_share"]) * 100

    ax.fill_between(days, lo_act, hi_act, color="#2563eb", alpha=0.25, label="Active 30-day state (lower–upper bounds)")
    ax.plot(days, lo_act, color="#1d4ed8", lw=1.8)
    ax.fill_between(days, lo_q, hi_q, color="#d97706", alpha=0.25)
    ax.plot(days, lo_q, color="#b45309", lw=1.0, alpha=0.85, label="Qualifying (≥$100) on that single day")
    for m in (90, 180, 365, 540, 730):
        ax.axvline(m, color="#94a3b8", ls="--", lw=0.8)
        ax.text(m + 4, 96, f"d{m}: {lo_act[m-1]:.0f}%", fontsize=8, color="#334155", va="top")
    ax.set(
        xlim=(1, N_FOLLOW),
        ylim=(0, 102),
        xlabel="Follow-up day after Oct 15, 2024 (UTC)",
        ylabel="Share of 198 eligible tokens (%)",
        title="Ethereum eligible tokens (n=198): daily active share across Uniswap V2+V3 WETH venues",
    )
    ax.legend(loc="upper right", frameon=True)
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(p1, dpi=170, bbox_inches="tight")
    plt.close(fig)

    # Figure 2: Return blips comparison + distribution of post-confirmation qualifying days
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8))
    groups = [
        ("First return\nday (n=152)", res_lo["R3_concentration"]["first_return_day"]["pooled_days"]),
        ("All post-spell\nqual. days", res_lo["R3_concentration"]["post_spell_all"]["pooled_days"]),
        ("Pre-spell\n(event tokens)", res_lo["R3_concentration"]["benchmark_pre_spell_event"]["pooled_days"]),
        ("No-spell\n(43 censored)", res_lo["R3_concentration"]["benchmark_censored"]["pooled_days"]),
    ]
    labels = [g[0] for g in groups]
    one_swap = [g[1]["share_one_swap"] * 100 for g in groups]
    top80 = [g[1]["share_top_ge_80pct"] * 100 for g in groups]
    x = np.arange(len(labels))
    w = 0.36
    axes[0].bar(x - w / 2, one_swap, w, color="#dc2626", label="Exactly 1 swap (%)")
    axes[0].bar(x + w / 2, top80, w, color="#2563eb", label="Top swap ≥80% of daily WETH (%)")
    for i, (a, b) in enumerate(zip(one_swap, top80)):
        axes[0].text(i - w / 2, a + 1.5, f"{a:.1f}%", ha="center", fontsize=8)
        axes[0].text(i + w / 2, b + 1.5, f"{b:.1f}%", ha="center", fontsize=8)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels, fontsize=8.5)
    axes[0].set(ylim=(0, 105), ylabel="Share of qualifying days (%)",
                title="Single-trade concentration (pooled qualifying days, lower bound)")
    axes[0].legend(loc="upper right", fontsize=8.5)
    axes[0].grid(axis="y", alpha=0.2)

    b = res_lo["R2_persistence"]["post_qual_day_buckets_returning"]
    bk_labels = ["0\n(no return)", "1 day", "2–5 days", "6–29 days", "≥30 days"]
    bk_vals = [res_lo["R2_persistence"]["no_return"], b["eq_1"], b["2_to_5"], b["6_to_29"], b["ge_30"]]
    bars = axes[1].bar(bk_labels, bk_vals, color=["#64748b", "#ef4444", "#f97316", "#eab308", "#16a34a"])
    for bar, v in zip(bars, bk_vals):
        axes[1].text(bar.get_x() + bar.get_width() / 2, v + 1.2, str(v), ha="center", fontsize=9)
    axes[1].set(ylabel="Tokens (out of 155 with first 30-day spell)",
                ylim=(0, max(bk_vals) + 12),
                title="Post-confirmation ≥$100 days per token (days c+1 to 762)")
    axes[1].grid(axis="y", alpha=0.2)

    fig.suptitle("Post-spell return activity across Uniswap V2+V3 WETH venues (not trader identity or coin lifetimes)",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(p2, dpi=170, bbox_inches="tight")
    plt.close(fig)


def main():
    disable_network()
    daily, hourly = day_prices(), ae.Hourly()
    s984, s985 = token_venues(), ae.phase3_venues()
    all_venues = {**s984, **s985}
    complete_venues = {t: v for t, v in all_venues.items() if v["complete"]}
    incomplete = {t: v["problems"] for t, v in all_venues.items() if not v["complete"]}
    assert len(complete_venues) == 498 and len(incomplete) == 2

    items = {}
    for tok, v in complete_venues.items():
        td = ae.token_data(v, daily, hourly)
        prim = ae.bounded(td["states"], 30, ae.ORIG)
        items[tok] = {
            "states": td["states"],
            "trade_stats": day_trade_stats(v["v2"] + v["v3"]),
            "primary": prim,
            "v2_pool": v["v2_pool"],
            "v3_pools": v["v3_pools"],
            "has_swaps": bool(v["v2"] or v["v3"]),
        }

    # Reproducibility gate: assert exact Phase 3 primary pooled headline
    primary_list = [x["primary"] for x in items.values()]
    assert sum(r is None for r in primary_list) == 0
    km = km_summary(primary_list)
    assert (km["eligible"], km["events"], km["censored"], km["median_days"]) == (198, 155, 43, 259.0), km

    eligible_items = {t: x for t, x in items.items() if x["primary"]["status"] == "eligible"}
    non_elig_items = {t: x for t, x in items.items() if x["primary"]["status"] != "eligible"}
    assert len(eligible_items) == 198 and len(non_elig_items) == 300

    res_lo, aux_lo = run_bound(eligible_items, non_elig_items, fill=False)
    res_hi, aux_hi = run_bound(eligible_items, non_elig_items, fill=True)

    # Write daily series CSV (refuse overwrite)
    csv_path = OUT / "daily_active_share.csv"
    if csv_path.exists():
        raise FileExistsError(csv_path)
    tmp_csv = csv_path.with_suffix(".csv.tmp")
    with open(tmp_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["day", "active_30_lower", "active_30_upper", "qual_lower", "qual_upper"])
        for d in range(1, N_FOLLOW + 1):
            w.writerow([
                d,
                f"{aux_lo['daily_active_share'][d-1]:.6f}",
                f"{aux_hi['daily_active_share'][d-1]:.6f}",
                f"{aux_lo['daily_qual_share'][d-1]:.6f}",
                f"{aux_hi['daily_qual_share'][d-1]:.6f}",
            ])
    tmp_csv.replace(csv_path)

    results = {
        "registration": (OUT / "prereg_sha256.txt").read_text(),
        "reproducibility_gate": {
            "complete_tokens": len(complete_venues),
            "incomplete_tokens": incomplete,
            "pooled_primary_30": km,
        },
        "lower": res_lo,
        "upper": res_hi,
    }
    write(OUT / "returns_results.json", results)
    make_figures(res_lo, aux_lo, res_hi, aux_hi)
    return results


if __name__ == "__main__":
    out = main()
    out.pop("registration")
    print(json.dumps(out, indent=1))
