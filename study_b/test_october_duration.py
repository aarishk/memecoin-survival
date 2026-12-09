from unittest.mock import patch

import pytest

import collect_october_duration as collection
from analyze_october_duration import duration, price_day
from collect_october_duration import block_scan, DAY, END, ENTRY, START
from controls import V2_SWAP


def log(block):
    return {"address": "0xpool", "blockNumber": hex(block),
            "timeStamp": hex(ENTRY+block), "transactionHash": f"0x{block:064x}",
            "logIndex": "0x0", "topics": [V2_SWAP],
            "data": "0x" + "".join(f"{n:064x}" for n in (1, 0, 0, 10))}


def test_split_capped_range_by_nonoverlapping_blocks():
    pair = {"pool": "0xpool", "creation_block": 1, "weth_side": 1}

    def get(params):
        a, b = params["fromBlock"], params["toBlock"]
        return "ok", [log(k) for k in (1, 4) if a <= k <= b][:2]

    with patch.object(collection, "PAGE_LIMIT", 2):
        swaps, ranges = block_scan(get, pair, 1, 4)
    assert [s[0] for s in swaps] == [1, 4]
    assert [(a, b) for a, b, *_ in ranges] == [(1, 4), (1, 2), (3, 4)]


def test_split_rejects_missing_parent_logs():
    pair = {"pool": "0xpool", "creation_block": 1, "weth_side": 1}
    get = lambda p: ("ok", [log(1), log(4)] if p["fromBlock"] == 1 and p["toBlock"] == 4 else [])
    with patch.object(collection, "PAGE_LIMIT", 2), pytest.raises(ValueError, match="split_dropped_logs"):
        block_scan(get, pair, 1, 4)


def test_failed_query_is_not_an_empty_interval():
    pair = {"pool": "0xpool", "creation_block": 1, "weth_side": 1}
    with pytest.raises(ValueError, match="http_429"):
        block_scan(lambda _: ("http_429", None), pair, 1, 4)


def test_bracket_ambiguous_and_missing_price_differ_from_zero():
    stamp = ENTRY+1800
    wei = 5 * 10**16
    hourly = lambda _: [(ENTRY, 1900), (ENTRY+3600, 2100)]
    assert price_day({stamp: wei}, ENTRY, {ENTRY: 2000}, hourly) == (100.0, None)
    assert price_day({stamp: wei}, ENTRY, {}, lambda _: []) == (None, None)
    assert price_day({}, ENTRY, {}, lambda _: []) == (0, False)


def test_requires_entry_and_confirms_spell_at_close_of_30th_day():
    assert duration({})["status"] == "no_qualifying_entry_day"
    assert duration({START: (100, True), ENTRY: (100, None)})["status"] == "unresolved_followup"
    known = duration({START: (100, True), ENTRY+30*DAY: (100, True)})
    assert known == {"status": "eligible", "duration_days": 30, "event": True, "later_100_day": True}
    always_active = {x: (100, True) for x in range(START, END, DAY)}
    assert duration(always_active)["duration_days"] == (END-ENTRY)//DAY
    assert not duration(always_active)["event"]
