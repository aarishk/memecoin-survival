"""Offline contracts and statistical checks for the shared survival scaffolding."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from lifelines.utils import concordance_index

from memesurv import demo, evaluate, splits, survival as S
from memesurv.config import Config


@pytest.mark.parametrize("times,scores,events", [
    ([40, 200, 761], [1.4, 0.87, 2.1], [1, 1, 0]),
    ([40, 40, 40, 761, 761], [0, 2, 2, 2, 3], [1, 1, 0, 1, 0]),
])
def test_c_index_matches_lifelines(times, scores, events):
    assert S.c_index(times, scores, events) == concordance_index(times, scores, events)
    assert np.isnan(S.c_index([10, 20], [1, 2], [0, 0]))


def test_shuffled_scores_have_chance_c_index():
    rng = np.random.default_rng(42)
    times = np.arange(1, 2001)
    event = (times % 3 != 0).astype(int)
    results = [S.c_index(times, rng.permutation(times), event) for _ in range(10)]
    assert np.mean(results) == pytest.approx(0.5, abs=0.02)


def test_paired_bootstrap_reuses_resamples():
    t = np.arange(10, 21)
    scores = {"a": np.sin(t), "b": -np.sin(t)}
    event = np.ones(len(t))
    boot = S.paired_bootstrap(t, scores, event, n_boot=100)
    again = S.paired_bootstrap(t, scores, event, n_boot=100)
    np.testing.assert_array_equal(boot["a"], again["a"])
    np.testing.assert_allclose(boot["a"] + boot["b"], 1)
    assert len(boot["a"]) == 100
    assert not len(S.paired_bootstrap(t, scores, np.zeros(len(t)))["a"])
    with pytest.raises(ValueError, match="matching inputs"):
        S.paired_bootstrap(t, {"short": [0.]}, event)


def test_kaplan_meier_and_logrank_ignore_unknown_dates():
    frame = pd.DataFrame({"chain": ["a", "a", "a", "b", "b"],
                          "time_days": [20, 50, np.nan, 40, 50], "event": [1, 0, 1, 1, 0]})
    fits = S.kaplan_meier(frame, "chain")
    assert fits.keys() == {"a", "b"}
    assert fits["a"].predict(20) == pytest.approx(0.5)
    assert fits["b"].predict(20) == pytest.approx(1)
    assert S.logrank(frame, "chain").test_statistic == pytest.approx(
        S.logrank(frame.dropna(), "chain").test_statistic)
    with pytest.raises(ValueError, match="at least two groups"):
        S.logrank(frame.iloc[:3], "chain")


def test_cox_scores_and_probability_mass():
    frame = pd.DataFrame({"time_days": [50, 70, 200, 250, 400, 500, 761, np.nan],
                          "event": [1, 1, 1, 1, 1, 1, 0, 1],
                          "x": [3., 1., 2., 1., 3., 0., 0., 100.]})
    model = S.fit_cox(frame, ["x"])
    assert model.durations.size == 7
    x = pd.DataFrame({"x": [0., 2.]})
    scores = S.cox_scores(model, x)
    p = S.cox_probabilities(model, x, 761)
    surv = model.predict_survival_function(x, times=[91, 365, 761]).to_numpy().T
    assert scores[0] > scores[1] and np.all(scores < 0)
    np.testing.assert_allclose(p[:, 0], 1 - surv[:, 0])
    np.testing.assert_allclose(p[:, 1], surv[:, 0] - surv[:, 1])
    np.testing.assert_allclose(p[:, 2], surv[:, 1] - surv[:, 2])
    np.testing.assert_allclose(p[:, 3], surv[:, 2])
    assert np.all(p >= 0) and np.allclose(p.sum(axis=1), 1)
    with pytest.raises(ValueError, match="after both category cutoffs"):
        S.cox_probabilities(model, x, 365)


def test_survival_csv_is_demo_only_and_validated(tmp_path):
    cfg = Config(tmp_path / "demo", demo=True)
    cohort = pd.DataFrame({"token_id": [f"base:{i}" for i in range(120)], "chain": "base"})
    snapshots = cohort[["token_id"]].assign(survive=[i % 8 == 0 for i in range(len(cohort))])
    with pytest.raises(ValueError, match="require demo"):
        demo.make_synthetic_survival(Config(tmp_path / "real"), cohort, snapshots)
    demo.make_synthetic_survival(cfg, cohort, snapshots)
    path = cfg.cache("survival.csv")
    lab = S.load_survival(path)
    assert tuple(lab.columns) == S.SURVIVAL_COLUMNS
    dates = lab.loc[lab["event"].eq(1) & lab["date_known"]]
    assert ((pd.to_datetime(dates["last_active_date"]) - pd.to_datetime(dates["entry_date"])).dt.days
            == dates["time_days"]).all()
    assert set(lab["category"].dropna()) == set(S.CATEGORIES)
    pd.concat([lab, lab.iloc[:1]]).to_csv(path, index=False)
    with pytest.raises(ValueError, match="one row per coin"):
        S.load_survival(path)
    with pytest.raises(FileNotFoundError, match="labels-v1"):
        S.load_survival(cfg.cache("absent.csv"))


def test_group_stratification_and_exact_real_validation_size(tmp_path):
    cfg = Config(tmp_path)
    ids = [f"base:{i}" for i in range(1201)]
    table = pd.DataFrame({"token_id": ids, "category": list(S.CATEGORIES) * 300 + [None], "date_known": True})
    table.loc[1200, "date_known"] = False
    text = pd.DataFrame({"token_id": ids, "text_hash": [f"h{i}" for i in range(len(ids))], "readable": True})
    master = pd.DataFrame({"token_id": ids, "domain": [f"g{i // 2}.com" for i in range(len(ids))]})
    # An unknown-date coin bridges two otherwise separate groups.
    text.loc[1200, "text_hash"] = text.loc[2, "text_hash"]
    master.loc[1200, "domain"] = master.loc[0, "domain"]
    result = splits.make_splits(cfg, text, table, master).set_index("token_id")
    assert result.loc[ids[0], "split"] == result.loc[ids[2], "split"]
    assert ids[-1] not in result.index
    assert result["split"].value_counts().to_dict() == {"test": 600, "train": 300, "val": 300}
    mix = pd.crosstab(result["split"], result["category"], normalize="index")
    assert (mix - 0.25).abs().to_numpy().max() < 0.02
    assert tuple(splits.load_splits(cfg).columns) == splits.SPLIT_COLUMNS
    with pytest.raises(ValueError, match="Cannot allocate"):
        splits._take_groups(pd.DataFrame({"A": [2, 2]}), 3, np.random.default_rng(0), exact=True)


def test_evaluation_pairs_valid_rows_and_counts_failures(tmp_path):
    cfg = Config(tmp_path, demo=True, n_boot=100)
    ids = list("abcde")
    split = pd.DataFrame({"token_id": ids, "site_group": ids, "split": "test"})
    split.to_csv(cfg.cache("splits.csv"), index=False)
    lab = pd.DataFrame({"token_id": ids, "category": ["A", "B", "C", "D", "D"],
                        "time_days": [10, 100, 400, 761, 761], "event": [1, 1, 1, 0, 0]})
    demo.write_mock_predictions(cfg, split)
    path = cfg.preds_dir / "demo_text.csv"
    rows = pd.read_csv(path)
    assert tuple(rows.columns) == S.PREDICTION_COLUMNS
    assert np.allclose(rows["score"], rows[list(S.PROBABILITY_COLUMNS)].to_numpy() @ np.arange(4))
    rows.assign(model="second").to_csv(cfg.preds_dir / "second.csv", index=False)
    rows.loc[0, "parse_ok"] = False
    rows.loc[0, "score"] = np.nan
    rows.iloc[:-1].to_csv(path, index=False)
    assert len(evaluate.load_predictions(cfg)["demo_text"]) == 4
    result = evaluate.evaluate(cfg, lab, make_figures=False).set_index("model")
    assert result["n_test"].eq(3).all()
    assert result.loc["demo_text", ["n_missing", "n_parse_failed"]].tolist() == [1, 1]
    assert result["c_index"].nunique() == 1
    rows["split"] = "val"
    rows.to_csv(path, index=False)
    with pytest.raises(ValueError, match="outside its declared held-out split"):
        evaluate.evaluate(cfg, lab, make_figures=False)


def test_notebook_setup_cells_are_valid_and_never_embed_the_secret():
    root = Path(__file__).resolve().parents[1] / "notebooks"
    for path in sorted(root.glob("0[1-3]*.ipynb")):
        cells = json.loads(path.read_text())["cells"]
        setup = "".join(next(cell["source"] for cell in cells if cell["cell_type"] == "code"))
        compile(setup, str(path), "exec")
        assert "userdata.get('GH_TOKEN')" in setup and "MEMESURV_GIT_HEADER" in setup
        assert "MEMESURV_DATA_ROOT" in setup and "P.setup(root, demo=DEMO)" in setup
