"""Offline replay of the saved evidence, independent of the event-scoring code."""
from collections import Counter
from pathlib import Path
import gzip
import json
import math

import numpy as np

ROOT = Path(__file__).resolve().parent / "october-duration"


def read(name):
    path = ROOT / name
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt") as stream:
        return json.load(stream)


def main():
    design = read("design.json")
    rows = read("duration_rows.json")
    summary = read("duration_summary.json")
    priced = read("valued_swap_days.json.gz")
    controls = read("ohlcv_controls.json")
    a, landmark, b = read("bounds.json")
    assert len(set(design["token_ids"])) == len(rows) == 100
    assert [r["token_id"] for r in rows] == design["token_ids"]
    assert len({r["pool"] for r in rows if r["pool"]}) == sum(bool(r["pool"]) for r in rows)
    pre = int(np.datetime64("2024-10-08T00:00:00", "s").astype(int))
    end = int(np.datetime64("2026-11-16T00:00:00", "s").astype(int))
    days = list(range(pre, end, 86400))
    expected_eligible = []
    for r in rows:
        token = r["token_id"]
        evidence = read(f"logs/{token.split(':')[1]}.json.gz")
        assert token == evidence["token_id"] and r["collection_status"] == evidence["status"]
        if r["collection_status"] != "covered":
            assert token not in priced and r["status"] == evidence["status"]
            continue
        logs = evidence["swaps"]
        assert len(logs) == len({(row[2], row[3]) for row in logs}) == r["swaps"]
        assert evidence["pair"]["creation_block"] <= landmark
        leaves = sorted((lo, hi, n) for lo, hi, s, n in evidence["ranges"] if s == "ok" and n < 1000)
        assert leaves[0][0] == max(a+1, evidence["pair"]["creation_block"]) and leaves[-1][1] == b
        assert all(x[1]+1 == y[0] for x, y in zip(leaves, leaves[1:]))
        assert sum(leaf[2] for leaf in leaves) == len(logs)
        observed_by_day = {str(stamp//86400*86400) for _, stamp, *_ in logs}
        assert set(priced[token]) == observed_by_day
        signal = [priced[token].get(str(d), [0, False])[1] for d in days]
        if True not in signal[:7]:
            assert r["status"] == ("unresolved_entry" if None in signal[:7] else "no_qualifying_entry_day")
        elif None in signal[7:]:
            assert r["status"] == "unresolved_followup"
        else:
            assert r["status"] == "eligible"
            followup = np.asarray(signal[7:], dtype=int)
            ending_indices = np.flatnonzero(np.convolve(followup, np.ones(30, dtype=int), mode="valid") == 0)
            event = len(ending_indices) != 0
            event_day = int(ending_indices[0])+30 if event else len(followup)
            assert r["event"] == event and r["duration_days"] == event_day
            assert r["later_100_day"] == (event and bool(followup[event_day:].any()))
            expected_eligible.append(r)
    assert summary["eligibility_counts"] == dict(Counter(r["status"] for r in rows))
    assert summary["eligible"] == len(expected_eligible)
    assert summary["events"] == sum(r["event"] for r in expected_eligible)
    classified = [x for x in controls if x.get("agrees") is not None]
    gate = len({x["pool"] for x in classified}) >= 3 and all(
        x["qualified"] == (x["gecko_usd"] >= 100) for x in classified
    ) and {x["qualified"] for x in classified} == {True, False}
    assert summary["reference_gate_passed"] == gate
    assert summary["curve_reported"] == (gate and summary["eligible"] >= 20 and summary["events"] >= 5)
    if summary["curve_reported"]:
        assert math.isclose(summary["no_spell_at_end"], summary["censored"]/summary["eligible"])
    print(f"Offline replay passed: {len(rows)} coins, {summary['eligible']} eligible, {summary['events']} events.")


if __name__ == "__main__":
    main()
