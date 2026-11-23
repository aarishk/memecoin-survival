"""Offline tests. Run from the project folder:  python -m pytest -q tests"""
import json

import numpy as np
import pandas as pd
import pytest

from memesurv import data, labels, pipeline as P, splits, survival, webtext
from memesurv.config import EVM_CHAINS
from memesurv.groq_client import parse_score


@pytest.fixture(scope="module")
def cfg(tmp_path_factory):
    cfg = P.setup(tmp_path_factory.mktemp("proj"), demo=True)
    P.prepare(cfg)
    P.snapshot(cfg, "a")
    P.snapshot(cfg, "b")
    P.make_labels(cfg)
    return cfg


def test_master_matches_source_files(cfg):
    m = data.load_master(cfg)
    root = cfg.raw_dir / "data"
    assert len(m) == len(pd.read_csv(root / "confirmed_meme_coins.csv"))
    assert m["active_2024"].sum() == len(pd.read_csv(root / "economic_info_data.csv"))
    assert m["has_html"].sum() == len(pd.read_csv(root / "html_web_pages_path.csv"))
    assert set(m["chain"]) == {"ethereum", "bsc", "base", "solana"}      # 'binance-smart-chain' was mapped
    assert m.loc[m["active_2024"], "age_days"].between(0, 5000).all()


def test_other_platforms_are_kept_but_outside_the_study():
    chain = data.to_chain(pd.Series(["Ethereum", "binance-smart-chain", "dogechain", "bitcoin cash"]))
    assert list(chain) == ["ethereum", "bsc", "dogechain", "bitcoin cash"]
    assert list(chain.isin(set(data.CHAIN_ALIASES.values()))) == [True, True, False, False]


def test_labels_match_mock_exchange_truth(cfg):
    """Covers: 30-address batches, EVM address casing, the pair cap re-check and two snapshots."""
    truth = json.loads(cfg.cache("mock_truth.json").read_text())
    m = data.load_master(cfg)
    act = m[m["active_2024"]]
    lab = labels.load_labels(cfg).set_index("token_id")["survive"]
    expected = {}
    for r in act.itertuples():
        t = truth[f"{r.chain}|{r.match_address}"]
        alive = any(p["vol"] >= 100 and p["liq"] >= 1000 for p in t["pairs"])
        expected[r.token_id] = int(alive and not t["flips"])
    exp = pd.Series(expected)
    assert (lab.reindex(exp.index) == exp).all()
    many_pools = [r.token_id for r in act.itertuples() if len(truth[f"{r.chain}|{r.match_address}"]["pairs"]) > 30]
    assert many_pools and lab.reindex(many_pools).sum() > 0      # rescued by the one-by-one re-check


def test_snapshot_is_resumable(cfg):
    class Boom:
        def get(self, *a, **k):
            raise AssertionError("no API call should be needed on a re-run")
    m = data.load_master(cfg)
    client = labels.DexScreenerClient(session=Boom(), requests_per_minute=10 ** 6)
    pairs = labels.fetch_snapshot(cfg, m[m["active_2024"]], "a", client=client)
    assert len(pairs) > 0


def test_web_page_analysis_joins_on_url_when_keys_are_absent(tmp_path):
    cfg2 = P.setup(tmp_path, demo=True)
    f = cfg2.raw_dir / "data" / "web_page_analysis.csv"
    pd.read_csv(f).drop(columns=["address", "platform"]).to_csv(f, index=False)
    m = data.build_master(cfg2, verbose=False)
    assert m["registrar"].notna().sum() > 0.9 * m["has_website"].sum()


def test_unix_timestamps_are_parsed():
    s = pd.Series(["1714521600", "1700000000", None])
    out = data._to_naive_utc(s)
    assert out.iloc[0] == pd.Timestamp("2024-05-01")


def test_html_to_text_and_readability():
    html = ("<html><head><title>Doge Moon</title><style>p{color:red}</style></head><body>"
            "<script>var secret=1</script><p>" + "community token roadmap " * 30 + "</p></body></html>")
    text = webtext.html_to_text(html)
    assert "secret" not in text and "color:red" not in text and text.startswith("Doge Moon")
    assert webtext.is_readable(text, 40) == (True, "ok")
    assert webtext.is_readable("This domain is for sale. " * 12, 40)[0] is False
    assert webtext.is_readable("short page", 40) == (False, "too_short")


def test_splits_never_share_a_site(cfg):
    P.website_text(cfg)
    s = P.split(cfg, force=True)
    full = splits.load_splits(cfg)
    assert full.groupby("site_group")["split"].nunique().max() == 1
    text = pd.read_parquet(cfg.cache("website_text.parquet")).merge(full, on="token_id")
    assert text.groupby("text_hash")["split"].nunique().max() == 1
    assert {"train", "val", "test"} <= set(s["split"])
    again = P.split(cfg)                                    # second call must not move coins
    assert (again.set_index("token_id")["split"] == s.set_index("token_id")["split"]).all()


def test_yes_no_tokens_and_scoring(cfg):
    from memesurv.lm import YesNoScorer
    sc = YesNoScorer(**cfg.models["fingpt"])               # base model + LoRA adapter path
    assert sc.yes_ids and sc.no_ids and not set(sc.yes_ids) & set(sc.no_ids)
    share, mass, n = sc.score(lambda scale: "coin text " * int(50 * scale))
    assert 0 <= share <= 1 and 0 < mass <= 1 and n > 0
    sc.max_prompt_tokens = 40                               # forces the prompt-shrinking path
    share, mass, n = sc.score(lambda scale: "coin text " * int(200 * scale))
    assert 0 <= share <= 1


def test_parse_score():
    assert parse_score("85") == 0.85
    assert parse_score("About 7 percent.") == 0.07
    assert parse_score("Probability: 100") == 1.0
    assert parse_score("no idea") is None
    assert parse_score("2026") is None


def test_full_demo_run(tmp_path):
    res = P.run_demo(tmp_path)
    assert set(res["model"]) == {"cox", "demo_text"}
    assert res["c_index"].between(0, 1).all() and (res["c_index_lo"] <= res["c_index_hi"]).all()
    labeled = survival.load_survival(tmp_path / "cache_demo" / "survival.csv")
    assert set(labeled["category"].dropna()) == set(survival.CATEGORIES)
    assert labeled.loc[~labeled["date_known"], "time_days"].isna().all()
    assert labeled["alive_snapshots"].eq(labeled["event"].eq(0)).all()
    out = tmp_path / "outputs_demo"
    for model in ("cox", "demo_text"):
        predictions = pd.read_csv(out / "predictions" / f"{model}.csv")
        assert tuple(predictions.columns) == survival.PREDICTION_COLUMNS
        assert set(predictions["split"]) == {"val", "test"}
        assert np.allclose(predictions[list(survival.PROBABILITY_COLUMNS)].sum(axis=1), 1)
        assert predictions["parse_ok"].all()
        assert (out / f"confusion_{model}.csv").exists()
    for f in ["c_index_by_model.png", "roc_curves.png"]:
        assert (out / "figures" / f).exists()
