"""Checks that the registered secondary analyses reduce to the primary result where they should."""
import pytest

from analyze_october_duration import duration
from analyze_october_persistence import (DAY, ENTRY, START, N_FOLLOW, a1_bounds, endpoint, km_summary,
                                         load, original, recurrence)


@pytest.fixture(scope="module")
def data():
    return load()


def test_generalised_endpoint_equals_duration_and_stored_rows(data):
    rows, pools = data
    for p in pools.values():
        stored = {k: p["row"][k] for k in ("status", "duration_days", "event", "later_100_day") if k in p["row"]}
        assert endpoint(p["states"], 30) == duration(p["states"]) == stored


def test_primary_km_reproduces_reported_median_and_interval(data):
    _, pools = data
    km = km_summary([p["row"] for p in pools.values() if p["row"]["status"] == "eligible"])
    assert (km["eligible"], km["events"], km["censored"]) == (24, 22, 2)
    assert km["median_days"] == 183 and km["median_ci"] == [98, 223]
    assert abs(km["no_spell_at_end"] - 2 / 24) < 1e-12


def test_bounds_equal_original_for_pools_without_ambiguous_days(data):
    _, pools = data
    clean = {t: p for t, p in pools.items() if None not in {v[1] for v in p["states"].values()}}
    assert all(p["row"]["status"] != "unresolved_followup" for p in clean.values())
    assert a1_bounds(pools)["unresolved_pools"] == 10
    for t, p in clean.items():
        assert duration(p["states"]) == endpoint(p["states"], 30, lambda d, v: True if v[1] is None else v[1]) \
            == endpoint(p["states"], 30, lambda d, v: False if v[1] is None else v[1])


def test_point_estimate_at_100_agrees_with_every_classified_day(data):
    _, pools = data
    for p in pools.values():
        for usd, q in p["states"].values():
            if q is not None:
                assert (usd >= 100) == q


def test_one_swap_minimum_reproduces_primary(data):
    _, pools = data
    for p in pools.values():
        one = (lambda c: lambda d, v: v[1] if not v[1] else c[d] >= 1)(p["counts"])
        assert endpoint(p["states"], 30, one) == endpoint(p["states"], 30, original)


def test_recurrence_on_a_toy_signal():
    follow = [False] * N_FOLLOW
    follow[39] = True            # day 40: first return after a confirmation on day 30
    assert recurrence(follow, 30) == {"return_day": 40, "return_gap": 10, "gap_time": 30, "gap_event": True}
    follow = [True] * N_FOLLOW
    assert recurrence(follow, 30)["gap_event"] is False
    assert recurrence([False] * N_FOLLOW, 30) is None
