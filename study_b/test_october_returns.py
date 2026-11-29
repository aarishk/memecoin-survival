"""Offline unit tests for Phase 4 (october-returns) and Phase 3 helpers (no network)."""
import analyze_october_expansion as ae
import analyze_october_returns as ar
from collect_october_duration import DAY, ENTRY, START


def test_active_30_series_respects_window_edges():
    follow = [False] * 40
    follow[0] = True     # day 1 qualifying -> active on days 1..30, inactive on day 31
    act = ar.active_30_series(follow)
    assert all(act[:30])
    assert not any(act[30:])
    follow[34] = True    # day 35 qualifying -> active on days 35..40
    act2 = ar.active_30_series(follow)
    assert not any(act2[30:34])
    assert all(act2[34:])


def test_return_episodes_closed_and_censored():
    follow = [False] * 120
    # First spell confirmed at c=30 (days 1..30 False)
    follow[34] = True    # day 35: episode 1 starts (1 qualifying day)
    # days 36..65 are 30 consecutive False -> closes at day 65 with active_span=1
    follow[79] = True    # day 80: episode 2 starts
    follow[84] = True    # day 85: episode 2 continues (2 qualifying days)
    # days 86..115 are 30 consecutive False -> closes at day 115 with active_span=6
    follow[118] = True   # day 119: episode 3 starts, censored at day 120 (span=2)
    eps = ar.return_episodes(follow, 30)
    assert len(eps) == 3
    assert eps[0] == {"start_day": 35, "confirm_quiet_day": 65, "active_span_days": 1, "qual_days": 1, "censored": False}
    assert eps[1] == {"start_day": 80, "confirm_quiet_day": 115, "active_span_days": 6, "qual_days": 2, "censored": False}
    assert eps[2] == {"start_day": 119, "confirm_quiet_day": None, "active_span_days": 2, "qual_days": 1, "censored": True}


def test_day_trade_stats_ignores_zero_wei_and_computes_top_share():
    swaps = [
        [1, ENTRY + 10, "0x1", 0, "0"],
        [2, ENTRY + 20, "0x2", 1, "100"],
        [3, ENTRY + 30, "0x3", 2, "300"],
        [4, ENTRY + DAY + 5, "0x4", 0, "500"],
    ]
    st = ar.day_trade_stats(swaps)
    assert st[ENTRY] == (2, 0.75)
    assert st[ENTRY + DAY] == (1, 1.0)


def test_non_eligible_partition_mutually_exclusive():
    items = {
        "a": {"v2_pool": None, "v3_pools": [], "has_swaps": False, "states": {}},
        "b": {"v2_pool": "0xp", "v3_pools": [], "has_swaps": False, "states": {}},
        "c": {"v2_pool": "0xp", "v3_pools": [], "has_swaps": True, "states": {ENTRY: (50.0, False)}},
        "d": {"v2_pool": "0xp", "v3_pools": [], "has_swaps": True, "states": {ENTRY: (100.0, None)}},
    }
    lo = ar.non_eligible_partition(items, fill=False)
    hi = ar.non_eligible_partition(items, fill=True)
    assert (lo["no_v2_or_v3_pool"], lo["pool_zero_swaps"], lo["swaps_no_followup_100_day"], lo["followup_100_day_tokens"]) == (1, 1, 2, 0)
    assert (hi["no_v2_or_v3_pool"], hi["pool_zero_swaps"], hi["swaps_no_followup_100_day"], hi["followup_100_day_tokens"]) == (1, 1, 1, 1)


def test_phase3_bounded_resolves_when_bounds_match_and_flags_when_they_differ():
    # Entry qualifying, day 15 ambiguous, days 1..30 otherwise False -> differs on 30-day spell
    states_diff = {START: (150.0, True), ENTRY + 14 * DAY: (100.0, None)}
    assert ae.bounded(states_diff, 30, ae.ORIG) is None
    # Entry qualifying, day 40 ambiguous (after day-30 confirmation), day 50 qualifying -> identical
    states_same = {START: (150.0, True), ENTRY + 39 * DAY: (100.0, None), ENTRY + 49 * DAY: (200.0, True)}
    res = ae.bounded(states_same, 30, ae.ORIG)
    assert res == {"status": "eligible", "duration_days": 30, "event": True, "later_100_day": True}
