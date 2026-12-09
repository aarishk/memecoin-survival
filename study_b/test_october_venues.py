"""Offline checks for the Phase 2 V3 collector (no network)."""
from controls import V3_SWAP
import collect_october_venues as venues
from collect_october_venues import POOL_CREATED, WETH, keccak, pad, scan, v3_address, v3_pools

USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"


def test_event_topics_match_their_signatures():
    assert POOL_CREATED == "0x783cca1c0412dd0d695e784568c96da2e9c22ff989357a2e8b1d9b2b4e6b7118"
    assert "0x" + keccak(b"Swap(address,address,int256,int256,uint160,uint128,int24)").hex() == V3_SWAP


def test_create2_derivation_reproduces_a_known_mainnet_pool():
    # Uniswap V3 USDC/WETH 0.05% pool on Ethereum mainnet.
    assert v3_address(USDC, WETH, 500) == "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"


def _event(token0, token1, fee, pool, block=20_000_000):
    return {"address": venues.V3_FACTORY, "blockNumber": hex(block), "transactionHash": "0x" + "ab" * 32,
            "topics": [POOL_CREATED, pad(token0), pad(token1), "0x" + f"{fee:064x}"],
            "data": "0x" + f"{10:064x}" + pad(pool)[2:]}


def test_v3_pool_discovery_accepts_only_create2_consistent_pools():
    token = "0xffffffffffffffffffffffffffffffffffffffff"          # sorts after WETH, so WETH is token0
    good = v3_address(WETH, token, 3000)
    status, pools = v3_pools(lambda p: ("ok", [_event(WETH, token, 3000, good)]), token, 1)
    assert status == "ok" and pools[0]["pool"] == good and pools[0]["weth_side"] == 0 and pools[0]["fee"] == 3000
    bad = "0x" + "12" * 20
    assert v3_pools(lambda p: ("ok", [_event(WETH, token, 3000, bad)]), token, 1)[0] == "create2_mismatch"
    assert v3_pools(lambda p: ("ok", []), token, 1) == ("ok", [])
    assert v3_pools(lambda p: ("http_429", None), token, 1) == ("http_429", None)


def test_scan_uses_the_v3_topic_and_decodes_the_signed_weth_leg():
    pool = {"pool": "0xpool", "creation_block": 1, "weth_side": 1}
    amount1 = -(3 * 10**17) % 2**256                                 # WETH leaving the pool (signed int256)
    data = "0x" + f"{5:064x}" + f"{amount1:064x}" + "0" * 64 * 3
    seen = {}

    def get(params):
        seen.update(params)
        return "ok", [{"address": "0xpool", "blockNumber": hex(2), "timeStamp": hex(venues.base.ENTRY),
                       "transactionHash": "0x" + "cd" * 32, "logIndex": "0x1", "topics": [V3_SWAP], "data": data}]

    out = scan(get, pool, 0, 10, V3_SWAP, 5)
    assert seen["topic0"] == V3_SWAP and out["status"] == "covered"
    assert out["swaps"][0][4] == str(3 * 10**17)
    assert venues.base.V2_SWAP != V3_SWAP and venues.base.POOL_CALLS == 65   # patches are restored


def test_new_pricing_path_reproduces_frozen_valuations_without_network(monkeypatch):
    import analyze_october_venues as av
    from analyze_october_duration import daily_swap_states, day_prices
    from collect_october_duration import read

    def no_network(*args, **kwargs):
        raise AssertionError("network call in an offline test")

    monkeypatch.setattr(av, "price_chart", no_network)
    monkeypatch.setattr(av, "HOURLY_BUDGET", 0)          # uncached days behave like an exhausted budget
    hourly, daily = av.VenueHourly(), day_prices()
    valued = read(av.SRC / "valued_swap_days.json.gz")
    newly_priced = []
    for row in read(av.SRC / "duration_rows.json"):
        if row["collection_status"] != "covered":
            continue
        swaps = read(av.SRC / "logs" / f"{row['token_id'].split(':')[1]}.json.gz")["swaps"]
        mine = daily_swap_states(swaps, daily, hourly)
        frozen = {int(k): (v[0], v[1]) for k, v in valued[row["token_id"]].items()}
        assert set(mine) == set(frozen)
        for day, (usd, q) in mine.items():
            if frozen[day][1] is None and not (av.SRC / "hourly" / f"{day}.json").exists() \
                    and (av.OUT / "hourly" / f"{day}.json").exists():
                # Ambiguous in the frozen run only because its 240-request hourly cap was hit; Phase 2 later
                # fetched this day's hourly prices into october-venues/hourly, so it may now resolve.
                newly_priced.append(day)
                continue
            assert q == frozen[day][1] and (usd == frozen[day][0] or abs(usd - frozen[day][0]) < 1e-9 * max(1, abs(usd)))
    assert len(newly_priced) <= 3, newly_priced          # the three days found on Nov 26, 2026


def test_bounds_helper():
    from analyze_october_venues import bounded
    from collect_october_duration import START
    assert bounded({})["result"] == {"status": "no_qualifying_entry_day"}
    assert bounded({START: (100, True)})["resolved"]
