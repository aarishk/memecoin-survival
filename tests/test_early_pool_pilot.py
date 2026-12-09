import pandas as pd
import pytest

from memesurv import early_pool_pilot as P
from memesurv.config import Config


def test_uniswap_pair_derivation_matches_known_public_pool():
    pytest.importorskip("Crypto.Hash.keccak")
    usdc = "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"
    expected = "0xb4e16d0168e52d35cacd2c6185b44281ec28c9dc"
    assert P.uniswap_v2_pair(usdc) == P.uniswap_v2_pair(P.WETH, usdc) == expected
    with pytest.raises(ValueError):
        P.uniswap_v2_pair(P.WETH)


def test_early_sampling_uses_no_november_status_or_pool_listing():
    pytest.importorskip("Crypto.Hash.keccak")
    cohort = pd.DataFrame({"token_id": [f"c:{i}" for i in range(1, 130)], "active_2024": True, "chain": "ethereum",
                           "match_address": [f"0x{i:040x}" for i in range(1, 130)]})
    cohort.loc[120:, "chain"] = "base"
    selected, n = P.sample_potential_pools(cohort, 42)
    revised, other = P.sample_potential_pools(cohort.sample(frac=1, random_state=21).assign(november_alive=True), 42)
    assert n == other == 120
    assert len(selected) == selected["pair_address"].nunique() == P.SAMPLE
    assert list(selected["token_id"]) == list(revised["token_id"])


def test_june_activity_with_incomplete_followup_is_not_scored_as_failure(tmp_path, monkeypatch):
    cfg = Config(tmp_path)
    master = tmp_path / "master.parquet"
    pd.DataFrame({"active_2024": [True, True], "chain": "ethereum", "token_id": ["a", "b"],
                  "match_address": ["a", "b"]}).to_parquet(master, index=False)
    frame = pd.DataFrame({"token_id": ["a", "b"], "pair_address": ["pool_a", "pool_b"]})
    monkeypatch.setattr(P, "sample_potential_pools", lambda master, seed: (frame, 2))

    class Cached:
        def pool_volumes(self, chain, address):
            return {P.START: 150} if address == "pool_a" else {}

    result = P.run(cfg, master, Cached())
    assert result["june_entry_activity_observed"] == 1
    assert result["eligible"] == result["events"] == 0
    assert result["curve_reported"] is False and result["median_days"] is None
