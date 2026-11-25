"""Offline checks for the separated fixed-horizon and observed-pool studies."""
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import numpy as np
import pandas as pd
import pytest

from memesurv import fixed_horizon as H, fixed_horizon_models as M, pool_duration as D
from memesurv.config import Config


def write_journal(path, cohort, values, when):
    with path.open("w") as stream:
        for offset in range(0, len(cohort), 10):
            chunk = cohort.iloc[offset:offset + 10]
            pairs = [{"baseToken": {"address": addr}, "pairAddress": "pool" + addr, "dexId": "mock",
                      "volume": {"h24": volume}, "liquidity": {"usd": 2000}}
                     for addr, volume in zip(chunk["match_address"], values[offset:offset + 10])]
            stream.write(json.dumps({"kind": "batch", "chain": "base", "addresses": chunk["match_address"].tolist(),
                                     "pairs": pairs, "time": when}) + "\n")


@pytest.fixture
def prepared(tmp_path):
    source = tmp_path / "original"
    source.mkdir()
    addresses = [f"0x{i:04x}" for i in range(80)]
    master = pd.DataFrame({"token_id": ["base:" + a for a in addresses], "chain": "base",
                           "match_address": addresses, "active_2024": True, "domain": [f"site{i // 2}" for i in range(80)],
                           "name": "Test Coin", "symbol": "TST", "created": pd.Timestamp("2023-01-01"),
                           "age_days": 100., "market_cap": np.arange(80) * 50, "volume": np.arange(80),
                           "domain_expiry": pd.Timestamp("2025-01-01"), "registrar": "Test",
                           **{name: True for name in ("has_logo", "has_website", "has_html", "has_twitter",
                                                      "has_telegram", "has_discord")}})
    master.loc[0, "created"] = pd.Timestamp("2024-10-20")
    text = pd.DataFrame({"token_id": master["token_id"], "readable": True, "text_hash": [f"hash{i}" for i in range(80)],
                         "text": ["test coin bright pink site" if i % 3 else "test coin purple group" for i in range(80)]})
    master.to_parquet(source / "master.parquet", index=False)
    text.to_parquet(source / "website_text.parquet", index=False)
    a, b = source / "dex_a.jsonl", tmp_path / "dex_b.jsonl"
    write_journal(a, master, [150 if i % 3 else 20 for i in range(80)], 1794790000)
    write_journal(b, master, [150 if i % 4 else 20 for i in range(80)], 1795390000)
    replay, _ = H.read_snapshot(a, master)
    replay.to_parquet(source / "dex_a_pairs.parquet", index=False)
    cfg = Config(tmp_path / "new", val_size=20, n_boot=30)
    H.prepare(cfg, source, b)
    return cfg, source


def test_replay_requires_every_cohort_address(tmp_path):
    cohort = pd.DataFrame({"chain": ["base", "base"], "match_address": ["a", "b"]})
    log = tmp_path / "journal.jsonl"
    write_journal(log, cohort.iloc[:1], [150], 10)
    with pytest.raises(ValueError, match="not recorded"):
        H.read_snapshot(log, cohort)


def test_prepare_validates_status_and_keeps_original_directory(prepared):
    cfg, source = prepared
    labels = pd.read_parquet(cfg.cache("labels.parquet"))
    assert labels["survive"].eq((labels["alive_a"] & labels["alive_b"]).astype(int)).all()
    assert labels["survive"].sum() == sum(i % 3 != 0 and i % 4 != 0 for i in range(80))
    assert labels["both_250_2500"].sum() == 0
    assert not (source / "dex_b_pairs.parquet").exists()
    assert not (source / "splits.csv").exists()
    assert len(pd.read_csv(cfg.out_dir / "manual_audit.csv")) == 50
    split = H.load_splits(cfg)
    assert split["split"].value_counts().to_dict() == {"test": 40, "train": 20, "val": 20}
    assert split.groupby("site_group")["split"].nunique().eq(1).all()
    assert pd.read_parquet(cfg.cache("features.parquet")).loc[0, "age_missing"] == 1
    assert len(H.text_frame(cfg)) == 80


def test_evaluation_reports_pending_then_pairs_complete_model_rows(prepared):
    cfg, _ = prepared
    (cfg.out_dir / "html_provenance.json").write_text(json.dumps({
        "capture_evidence": "Synthetic fixture", "text_cache_sha256": H.sha256(cfg.cache("website_text.parquet"))}))
    H.october_baseline(cfg)
    strict = pd.read_csv(cfg.out_dir / "stage1" / "october_indicators_cv.csv", keep_default_na=False)
    assert strict.loc[0, "features"].split(";") == H.OCTOBER_FEATURES
    oof = pd.read_csv(cfg.cache("october_baseline_oof.csv"))
    assert oof["token_id"].is_unique and set(oof["fold"]) == set(range(1, 6))
    assert oof.groupby("group")["fold"].nunique().eq(1).all()
    H.baseline(cfg)
    cpu = H.evaluate(cfg)
    assert cpu.loc[cpu["question"].eq("Q2"), "status"].ne("available").all()
    assert cpu.loc[cpu["question"].eq("Q1 benchmark"), "status"].eq("available").all()
    source = pd.read_csv(cfg.preds_dir / "tfidf_text.csv")
    for name in (*M.RUNS, "finbert"):
        frame = source.copy()
        frame["parse_ok"] = True
        if name == "qwen_icl":
            idx = frame.index[frame["split"].eq("test")][0]
            frame.loc[idx, ["parse_ok", "score"]] = [False, np.nan]
        frame.to_csv(cfg.preds_dir / f"{name}.csv", index=False)
    initial = (cfg.out_dir / "results.csv").read_text()
    choice = H.select_on_validation(cfg)
    assert choice["n_validation_compared"] == 20
    assert (cfg.out_dir / "results.csv").read_text() == initial
    real = H.evaluate(cfg)
    assert real["status"].eq("available").all()
    assert real["n_test"].eq(39).all() and real["n_expected_test"].eq(40).all()
    metrics = pd.read_csv(cfg.out_dir / "model_metrics.csv").set_index("model")
    assert metrics.loc["qwen_icl", "n_parse_failed"] == 1
    assert (real["difference_lo"] <= real["difference_hi"]).all()
    selected = (cfg.out_dir / "selected_prompted_model.txt").read_text().strip()
    masked = cfg.root / "masked" / "outputs" / "predictions"
    masked.mkdir(parents=True)
    source.assign(parse_ok=True, score=1 - source["score"]).to_csv(masked / f"{selected}.csv", index=False)
    name_only = cfg.root / "name_only" / "outputs" / "predictions"
    name_only.mkdir(parents=True)
    source.assign(score=1 - source["score"]).to_csv(name_only / f"{choice['best_text_model']}.csv", index=False)
    H.evaluate(cfg)
    for name in ("name_masking.csv", "website_body_ablation.csv"):
        control = pd.read_csv(cfg.out_dir / name)
        assert control["n_test"].eq(39).all()
        assert control["n_expected_test"].eq(40).all()
        assert control["positive_test_sites"].gt(0).all()
        assert control["bootstrap_attempts"].eq(cfg.n_boot).all()
        assert control["bootstrap_resamples"].between(1, cfg.n_boot).all()
    source.iloc[1:].to_csv(cfg.preds_dir / "qwen_icl.csv", index=False)
    with pytest.raises(ValueError, match="every fixed val/test coin"):
        H.evaluate(cfg)


def test_duration_requires_observed_baseline_and_detects_confirmation_day():
    days = list(range(D.START, D.END + D.DAY, D.DAY))
    complete = dict.fromkeys(days, 0.)
    assert D.measure_pool(complete) == ("below threshold in entry week", None, False)
    complete[days[0]] = 100.
    assert D.measure_pool(complete) == ("eligible", 30, True)
    # A late recovery doesn't un-trigger the first observed 30-day spell.
    complete[days[-1]] = 100.
    assert D.measure_pool(complete) == ("eligible", 30, True)
    for day in days[7::15]:
        complete[day] = 100.
    assert D.measure_pool(complete) == ("eligible", (D.END - D.ENTRY) // D.DAY, False)
    incomplete = {k: v for k, v in complete.items() if k != days[8]}
    assert D.measure_pool(incomplete) == ("incomplete daily history", None, False)


def test_duration_sensitivity_replays_identical_pools_and_counts_recovery(tmp_path):
    cfg = Config(tmp_path)
    files = cfg.cache("pool_duration_gecko")
    files.mkdir()
    d = D.ENTRY + 33 * D.DAY
    body = {"data": {"attributes": {"ohlcv_list": [[day, 1, 1, 1, 1, 100. if day in (D.START, d) else 0.]
            for day in range(D.START, D.END + D.DAY, D.DAY)]}}}
    (files / "2026-11-15_eth_demo.json").write_text(json.dumps({"status": 200, "body": body}))
    pd.DataFrame([{"chain": "ethereum", "pair_address": "demo", "status": "eligible", "days": 30, "event": True}]
                 ).to_csv(cfg.cache("pool_duration_rows.csv"), index=False)
    (cfg.out_dir / "stage1").mkdir()
    out = D.replay_sensitivity(cfg).set_index("spell_days")
    assert out.loc[30, "traded_again_within_30days"] == 1
    assert out.loc[60, "traded_again_by_end"] == 0
    assert out.loc[60, "events"] == 1  # the pool eventually has a second, longer low-volume spell
    assert (out["pools"] == 1).all()


def test_duration_report_does_not_claim_median_below_coverage_floor(tmp_path, monkeypatch):
    cfg = Config(tmp_path)
    pools = pd.DataFrame([(c, f"pool{i}") for c in D.NETWORKS for i in range(16)],
                         columns=["chain", "pair_address"])
    for tag in ("a", "b"):
        pools.to_parquet(cfg.cache(f"dex_{tag}_pairs.parquet"), index=False)
    assert len(D.sample_pools(pools, 42)) == 60
    assert len(D.sample_pools(pd.concat([pools, pools]), 42)) == 60
    monkeypatch.setattr(D.GeckoTerminal, "pool_volumes", lambda *args: {})
    assert D.run(cfg)["median_days"] is None
    assert not (cfg.out_dir / "stage1" / "pool_duration_curve.csv").exists()


def test_pinned_run_leaves_ablation_outside_the_core_folder(prepared, monkeypatch):
    cfg, _ = prepared
    import torch

    (cfg.out_dir / "html_provenance.json").write_text(json.dumps({
        "capture_evidence": "Synthetic fixture", "text_cache_sha256": H.sha256(cfg.cache("website_text.parquet"))}))
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    frame = M.mask_names(H.text_frame(cfg))
    assert frame["name"].eq("[COIN]").all() and frame["symbol"].eq("").all()
    assert not frame["text"].str.contains("test coin", case=False).any()

    def fake_runner(cfg, frame, model, mode, cache_suffix, retriever_revision, limit):
        assert model == "qwen" and mode == "rag"
        assert cfg.models["qwen"]["revision"] == M.REVISIONS["qwen"]["revision"]
        assert retriever_revision == M.EMBEDDING_REVISION
        assert len(cache_suffix) > 1
        return cfg.root, cache_suffix

    monkeypatch.setattr(M, "run_lm", fake_runner)
    backend = "rocm" if torch.version.hip else "cuda"
    root, orig = M.run(cfg, "qwen_rag", backend=backend)
    masked_root, mask_tag = M.run(cfg, "qwen_rag", masked=True, backend=backend)
    assert root == cfg.root and masked_root == cfg.root / "masked" and orig != mask_tag
    name_root, name_tag = M.run(cfg, "qwen_rag", name_only=True, backend=backend)
    assert name_root == cfg.root / "name_only" and name_tag not in (orig, mask_tag)
    monkeypatch.setattr(M, "prompt_code_hash", lambda: "changed scoring implementation")
    _, revised_tag = M.run(cfg, "qwen_rag", backend=backend)
    assert revised_tag != orig


def test_name_only_preserves_training_examples_but_never_searches_with_target_website():
    from memesurv.lm import retrieved_examples

    rows = pd.DataFrame({"split": ["train", "val", "test"], "text": ["training body", "validation body", "test body"],
                         "name": ["Example", "Validator", "Tester"], "symbol": ["TRN", "VAL", "TST"],
                         "site_group": ["training", "validation", "test"]})
    out = M.withhold_website_body(rows)
    assert out["text"].tolist() == ["training body", "", ""]
    assert M.withhold_website_body(rows, finetuned=True)["text"].eq("").all()

    class AvoidLeak:
        def query(self, search, k):
            assert search == ["Validator VAL", "Tester TST"]
            return [[0], [0]]

    targets = out[out["split"].ne("train")]
    references = retrieved_examples(AvoidLeak(), out[out["split"].eq("train")], targets, 1)
    assert [docs[0]["text"] for docs in references] == ["training body", "training body"]


def test_rag_returns_five_distinct_sites_using_each_sites_best_matching_coin():
    from memesurv.lm import retrieved_examples

    train = pd.DataFrame({"token_id": list("abcdefg"), "site_group": ["same", "same", "b", "c", "d", "e", "f"],
                          "text": [f"training body {i}" for i in range(7)]})
    queries = pd.DataFrame({"text": ["held-out website"]})

    class Ranked:
        def query(self, texts, k):
            assert texts == ["held-out website"] and k == len(train)
            return [[1, 0, 2, 3, 4, 5, 6]]

    examples = retrieved_examples(Ranked(), train, queries, 5)[0]
    assert [row["token_id"] for row in examples] == list("bcdef")
    assert len({row["site_group"] for row in examples}) == 5


def test_retrieval_ties_preserve_training_order():
    from memesurv.retrieval import Retriever

    retriever = Retriever("tfidf")
    retriever._index = np.ones((7, 2))
    retriever._embed = lambda texts: np.ones((len(texts), 2))
    assert retriever.query(["query"], 5) == [[0, 1, 2, 3, 4]]


def test_verified_common_core_cannot_drop_one_of_twenty_positive_sites(tmp_path):
    cfg = Config(tmp_path)
    pd.DataFrame().to_parquet(cfg.cache("capture_manifest.parquet"))
    frame = pd.DataFrame({"survive": [1] * 20 + [0],
                          "site_group": [f"site{i}" for i in range(21)]})
    H.require_positive_sites(cfg, frame, frame.index, 20, "test")
    with pytest.raises(ValueError, match="19 positive site groups"):
        H.require_positive_sites(cfg, frame, frame.index[1:], 20, "test")


def test_suite_selects_before_controls_and_resumes_complete_files(prepared, monkeypatch):
    cfg, _ = prepared
    (cfg.out_dir / "html_provenance.json").write_text(json.dumps({
        "capture_evidence": "Synthetic fixture", "text_cache_sha256": H.sha256(cfg.cache("website_text.parquet"))}))
    completed = []

    def fake_run(cfg, name, masked, backend, name_only):
        mode = "masked" if masked else "name_only" if name_only else "core"
        completed.append((name, mode))
        if mode != "core":
            assert (cfg.out_dir / "validation_choice.json").is_file()
            assert not (cfg.out_dir / "results.csv").exists()
        destination = cfg.preds_dir if mode == "core" else cfg.root / mode / "outputs" / "predictions"
        destination.mkdir(parents=True, exist_ok=True)
        pd.read_csv(cfg.preds_dir / "tfidf_text.csv").to_csv(destination / f"{name}.csv", index=False)

    monkeypatch.setattr(M, "run", fake_run)
    assert M.run_suite(cfg)["status"].eq("available").all()
    assert len(completed) == 7 and [mode for _, mode in completed[-2:]] == ["name_only", "masked"]
    assert (cfg.out_dir / "website_body_ablation.csv").is_file()
    M.run_suite(cfg)
    assert len(completed) == 7
    with pytest.raises(ValueError, match="don't mix"):
        M.run_suite(cfg, backend="rocm")
    (cfg.out_dir / "prompted_code_sha256.txt").write_text("older prompt implementation\n")
    with pytest.raises(ValueError, match="code changed"):
        M.run_suite(cfg)
    (cfg.out_dir / "prompted_code_sha256.txt").unlink()
    with pytest.raises(ValueError, match="unrecorded"):
        M.run_suite(cfg)


def test_rocm_backend_rejects_incompatible_pytorch():
    from types import SimpleNamespace

    has_gpu = SimpleNamespace(is_available=lambda: True)
    amd = SimpleNamespace(version=SimpleNamespace(hip="7.2"), cuda=has_gpu)
    nvidia = SimpleNamespace(version=SimpleNamespace(hip=None), cuda=has_gpu)
    M.validate_backend(amd, "rocm")
    M.validate_backend(nvidia, "cuda")
    with pytest.raises(RuntimeError, match="not built for ROCm"):
        M.validate_backend(nvidia, "rocm")
    with pytest.raises(RuntimeError, match="pass --backend rocm"):
        M.validate_backend(amd, "cuda")


def test_october_provenance_gate_blocks_post_october_text(prepared, tmp_path):
    cfg, _ = prepared
    path = tmp_path / "html.zip"
    with ZipFile(path, "w") as bundle:
        bundle.writestr(ZipInfo("site.html", (2024, 11, 19, 0, 0, 0)), "<p>Test</p>")
        bundle.writestr(ZipInfo("original.html", (2024, 10, 15, 0, 0, 0)), "<p>Test</p>")
    audit = H.audit_html_archive(path)
    assert audit["member_dates"] == {"2024-10-15": 1, "2024-11-19": 1}
    assert audit["all_member_mtimes_by_october"] is False
    (cfg.out_dir / "html_provenance.json").write_text(json.dumps(audit))
    for run_step in (H.baseline, H.evaluate, lambda cfg: M.run(cfg, "finbert")):
        with pytest.raises(ValueError, match="not cleared"):
            run_step(cfg)


def test_project_subdomain_kept_together_even_when_text_differs():
    assert H.site_group("project.gitbook.io", "a") == H.site_group("project.gitbook.io", "b")
    assert H.site_group("project.gitbook.io", "a") != H.site_group("another.gitbook.io", "a")
    assert H.site_group("gitbook.io", "a") != H.site_group("gitbook.io", "b")


def test_colab_notebook_is_tokenless_and_runs_all_core_models():
    path = Path(__file__).resolve().parents[1] / "notebooks/04_fixed_horizon_colab.ipynb"
    cells = json.loads(path.read_text())["cells"]
    code = "".join(next(cell["source"] for cell in cells if cell["cell_type"] == "code"))
    compile(code, str(path), "exec")
    assert all(name in code for name in M.RUNS)
    assert "GH_TOKEN" not in code and "DUNE_API_KEY" not in code


def test_optional_mlx_path_matches_last_token_logits():
    mx = pytest.importorskip("mlx.core")
    qwen = pytest.importorskip("mlx_lm.models.qwen2")
    from memesurv.local_mlx import MLXYesNoScorer

    model = qwen.Model(qwen.ModelArgs(model_type="qwen2", hidden_size=32, num_hidden_layers=1,
                                     intermediate_size=64, num_attention_heads=2, num_key_value_heads=2,
                                     rms_norm_eps=1e-6, vocab_size=16, max_position_embeddings=64))
    scorer = MLXYesNoScorer.__new__(MLXYesNoScorer)
    scorer.mx, scorer.model = mx, model
    scorer.yes_ids, scorer.no_ids = [2, 3], [4, 5]
    ids = mx.array([[1, 8, 3]])
    scorer._fit_prompt = lambda _: {"input_ids": ids}
    score, mass, size = scorer.score(None)
    expected = mx.softmax(model(ids)[0, -1])
    y, n = expected[mx.array([2, 3])].sum().item(), expected[mx.array([4, 5])].sum().item()
    assert score == pytest.approx(y / (y + n)) and mass == pytest.approx(y + n) and size == 3


def test_optional_mlx_adapter_merge_matches_lora_rule(tmp_path):
    mx = pytest.importorskip("mlx.core")
    nn = pytest.importorskip("mlx.nn")
    import torch
    from types import SimpleNamespace
    from memesurv.local_mlx import merge_fingpt

    targets = ["q_proj", "k_proj", "v_proj"]
    projections = nn.Module()
    weights = {}
    for name in targets:
        linear = nn.Linear(2, 2, bias=False)
        linear.weight = mx.zeros((2, 2))
        setattr(projections, name, linear)
        key = f"base_model.model.model.layers.0.self_attn.{name}.lora_"
        weights[key + "A.weight"] = torch.tensor([[1., 2.]])
        weights[key + "B.weight"] = torch.tensor([[3.], [4.]])
    torch.save(weights, tmp_path / "adapter_model.bin")
    (tmp_path / "adapter_config.json").write_text(json.dumps({
        "peft_type": "LORA", "target_modules": targets, "bias": "none",
        "fan_in_fan_out": False, "r": 1, "lora_alpha": 2}))
    merge_fingpt(SimpleNamespace(layers=[SimpleNamespace(self_attn=projections)]), tmp_path)
    for name in targets:
        np.testing.assert_array_equal(np.array(getattr(projections, name).weight), [[6, 12], [8, 16]])
