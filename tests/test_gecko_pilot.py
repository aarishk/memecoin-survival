"""Offline tests for the free historical-coverage check."""
import json

import pandas as pd
import pytest

from memesurv import gecko_pilot as G
from memesurv.config import Config


def body(volumes):
    return {"data": {"attributes": {"ohlcv_list": [[day, 1, 1, 1, 1, usd] for day, usd in volumes]}}}


class Response:
    def __init__(self, status, volumes=(), headers=None):
        self.status_code, self.volumes, self.headers = status, volumes, headers or {}

    def json(self):
        return body(self.volumes)


class Session:
    def __init__(self, *responses):
        self.responses, self.calls = iter(responses), []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return next(self.responses)


def test_sample_is_balanced_reproducible_and_independent_of_input_order():
    cohort = pd.DataFrame([(f"{chain}:{i}", chain) for chain in G.NETWORKS for i in range(31)],
                          columns=["token_id", "chain"])
    sample = G.sample_cohort(cohort)
    assert len(sample) == 100
    assert sample["chain"].value_counts().eq(25).all()
    assert sample["token_id"].is_unique
    assert G.sample_cohort(cohort.iloc[::-1])["token_id"].tolist() == sample["token_id"].tolist()


def test_daily_volumes_keep_only_unique_in_window_utc_days():
    day = G.END - G.DAY
    assert G.daily_volumes(body([(G.ENTRY, 999), (day, 0), (G.END, 125), (G.END + G.DAY, 999)])) == {
        day: 0.0, G.END: 125.0}
    for bad in ([(day, 2), (day, 3)], [(day, -1)], [(day + 1, 2)], [(day, float("nan"))]):
        with pytest.raises(ValueError, match="Invalid or duplicate"):
            G.daily_volumes(body(bad))


def test_known_pool_candidate_uses_combined_usd_but_requires_complete_days():
    d = G.END - 2 * G.DAY
    p = {d: 60, d + G.DAY: 10, G.END: 0}
    q = {d: 40, d + G.DAY: 0, G.END: 1}
    assert G.known_pool_evidence([p, q], 100) == (d, True)
    assert G.known_pool_evidence([p, q, {}], 100) == (d, False)
    assert G.known_pool_evidence([p, {d: 40, G.END: 0}], 100) == (d, False)
    assert G.known_pool_evidence([], 100) == (None, False)


def test_rate_limit_recovery_and_response_cache(monkeypatch, tmp_path):
    sleeps = []
    monkeypatch.setattr(G.time, "monotonic", lambda: 0.0)
    monkeypatch.setattr(G.time, "sleep", sleeps.append)
    session = Session(Response(429, headers={"Retry-After": "17"}), Response(200, [(G.END, 101)]), Response(404))
    client = G.GeckoTerminal(tmp_path, session)
    assert client.pool_volumes("ethereum", "0xAbCd") == {G.END: 101.0}
    assert sleeps == [0, 17]
    url, kwargs = session.calls[0]
    assert url.endswith("/eth/pools/0xabcd/ohlcv/day")
    assert kwargs["params"]["before_timestamp"] == G.END + G.DAY - 1
    assert kwargs["params"]["currency"] == "usd"
    assert kwargs["params"]["include_empty_intervals"] == "true"
    assert client.pool_volumes("solana", "SoLAddress") == {}
    assert session.calls[-1][0].endswith("/solana/pools/SoLAddress/ohlcv/day")
    resumed = G.GeckoTerminal(tmp_path, Session())
    assert resumed.pool_volumes("ethereum", "0xABCD") == {G.END: 101.0}
    assert resumed.pool_volumes("solana", "SoLAddress") == {}
    assert resumed.requests == 0 and resumed.cache_hits == 2


def test_http_denial_is_not_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(G.time, "sleep", lambda _: None)
    client = G.GeckoTerminal(tmp_path, Session(Response(403)))
    with pytest.raises(RuntimeError, match="HTTP 403"):
        client.pool_volumes("base", "0xABC")
    assert not list(tmp_path.iterdir())


def test_snapshot_window_checks_cohort_membership(tmp_path):
    cohort = pd.DataFrame({"chain": ["solana", "bsc"], "match_address": ["SoL", "0xabc"]})
    path = tmp_path / "a.jsonl"
    path.write_text(json.dumps({"kind": "batch", "chain": "solana", "addresses": ["SoL"], "time": G.END}) + "\n")
    with pytest.raises(ValueError, match="1 cohort coins not recorded"):
        G.snapshot_window(path, cohort)
    with path.open("a") as stream:
        stream.write(json.dumps({"kind": "batch", "chain": "bsc", "addresses": ["0xabc"], "time": G.END + 10}) + "\n")
    assert G.snapshot_window(path, cohort) == (
        pd.to_datetime(G.END, unit="s", utc=True), pd.to_datetime(G.END + 10, unit="s", utc=True))


def test_pilot_uses_both_snapshots_and_keeps_labels_untouched(tmp_path, monkeypatch):
    cfg = Config(tmp_path)
    cohort = pd.DataFrame(
        [(f"{chain}:{i}", chain, str(i), True) for chain in G.NETWORKS for i in range(25)],
        columns=["token_id", "chain", "match_address", "active_2024"])
    cohort.to_parquet(cfg.cache("master.parquet"), index=False)
    for tag, time in (("a", G.END + G.DAY + 45 * 60), ("b", G.END + 8 * G.DAY)):
        records = [{"kind": "batch", "chain": chain, "addresses": rows["match_address"].tolist(), "time": time}
                   for chain, rows in cohort.groupby("chain")]
        cfg.cache(f"dex_{tag}.jsonl").write_text("\n".join(map(json.dumps, records)) + "\n")
        pairs = pd.DataFrame([
            ("bsc", "0", "0xA", 100, 1000),
            ("ethereum", "1", "0xB" if tag == "a" else "0xb", 150 if tag == "a" else 25, 1000),
        ], columns=["chain", "match_address", "pair_address", "volume_h24", "liquidity_usd"])
        pairs.to_parquet(cfg.cache(f"dex_{tag}_pairs.parquet"), index=False)
    cfg.cache("splits.csv").write_text("existing splits\n")
    session = Session(Response(200, [(G.END - G.DAY, 110), (G.END, 0)]))
    monkeypatch.setattr(G.requests, "Session", lambda: session)
    monkeypatch.setattr(G.time, "sleep", lambda _: None)
    report = G.run_pilot(cfg)
    assert len(session.calls) == 1
    assert report["sampled"].sum() == 100
    assert report.loc["bsc", "confirmed_alive"] == 1
    assert report.loc["ethereum", "known_pool_candidates"] == 1
    assert report.loc["ethereum", "known_pool_candidate_rate"] == pytest.approx(1 / 25)
    assert report.loc["solana", "with_snapshot_pools"] == 0
    assert not cfg.cache("survival.csv").exists()
    assert cfg.cache("splits.csv").read_text() == "existing splits\n"
    assert (cfg.out_dir / "gecko_pilot_by_chain.csv").is_file()
