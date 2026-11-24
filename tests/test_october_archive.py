import hashlib
import gzip
import io
import json

import pandas as pd
import pytest

from memesurv import october_archive as A
from memesurv.commoncrawl_october import CommonCrawl, INDEX_PATH
from memesurv.config import Config
from memesurv.fixed_horizon import require_october_html

HOST = "project.example"
URL = f"https://{HOST}/coin"
STAMP = "20241020000000"
REPLAY = f"https://web.archive.org/web/{STAMP}id_/{URL}"
TEXT = " ".join(["Project Pebble is a friendly token and its website lists community events."] * 6)


class Response:
    def __init__(self, status=200, body=None, headers=None, raw=b""):
        self.status_code, self.body, self.headers = status, body, headers or {}
        self.encoding = "utf-8"
        self.raw = type("Raw", (io.BytesIO,), {"read": lambda self, n, **kw: io.BytesIO.read(self, n)})(raw)
        self.is_redirect = status in (301, 302)

    def json(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self.raw.close()

    def iter_content(self, chunk_size):
        while data := self.raw.read(chunk_size):
            yield data


class Session:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.urls = []

    def get(self, url, **kwargs):
        assert kwargs["allow_redirects"] is False
        self.urls.append(url)
        return next(self.responses)


def index_response():
    return Response(body={"archived_snapshots": {"closest": {
        "timestamp": STAMP, "available": True, "status": "200", "url": REPLAY}}})


def test_archive_checks_actual_replay_timestamp_and_does_not_visit_live_urls():
    wrong = Response(headers={"Memento-Datetime": "Thu, 21 Nov 2024 00:00:00 GMT",
                              "Content-Type": "text/html"}, raw=TEXT.encode())
    session = Session(index_response(), wrong)
    assert A.Wayback(session, gap=0).capture(URL)["status"] == "not_october_html"
    assert session.urls == [A.INDEX, REPLAY]
    escaped = Session(index_response(), Response(302, headers={"Location": URL}))
    assert A.Wayback(escaped, gap=0).capture(URL)["status"] == "redirect_outside_verified_project"
    valid = Response(headers={"Memento-Datetime": "Sun, 20 Oct 2024 00:00:00 GMT",
                              "Content-Type": "text/html"}, raw=f"<p>{TEXT}</p>".encode())
    result = A.Wayback(Session(index_response(), valid), gap=0).capture(URL)
    assert result["status"] == "readable" and result["text"] == TEXT
    assert result["capture_utc"] == "2024-10-20T00:00:00+00:00"
    assert len(result["html_sha256"]) == len(result["text_sha256"]) == 64


def test_wayback_rate_limit_stops_and_preserves_retry_after():
    session = Session(Response(429, headers={"Retry-After": "60"}))
    with pytest.raises(RuntimeError, match="Retry-After: 60"):
        A.Wayback(session, gap=0).capture(URL)
    assert session.urls == [A.INDEX]


def test_collection_resumes_at_url_level_but_checks_project_identity_per_coin(tmp_path, monkeypatch):
    frame = pd.DataFrame({"token_id": ["a", "b"], "website": URL, "name": ["Project Pebble", "Other"], "symbol": ""})
    stub = A.Wayback(gap=0)
    journal = tmp_path / "replay.jsonl"
    monkeypatch.setattr(stub, "capture", lambda _: {"status": "readable", "text": TEXT})
    first = A.collect(frame, journal, stub)
    monkeypatch.setattr(stub, "capture", lambda _: pytest.fail("already journaled"))
    second = A.collect(frame, journal, stub)
    pd.testing.assert_frame_equal(first, second)
    assert first["status"].tolist() == ["readable", "project_match_unconfirmed"]
    assert len(journal.read_text().splitlines()) == 1
    p = tmp_path / "prefetch.jsonl"
    staged = A.collect(frame, p, stub, seeds=(journal,))
    pd.testing.assert_frame_equal(staged, first)
    assert p.read_text() == ""


def test_journal_snapshot_can_skip_a_writer_open_tail(tmp_path):
    p = tmp_path / "open.jsonl"
    p.write_text(json.dumps({"source_url": URL, "status": "readable"}) + "\n" + '{"source_url":"part')
    assert set(A.read_journal(p, allow_open_tail=True)) == {URL}
    with pytest.raises(json.JSONDecodeError):
        A.read_journal(p)


def test_bounded_search_does_not_reuse_extra_positive_only_wayback():
    f = pd.DataFrame({"token_id": ["a", "b", "c"], "website": [URL, "https://a.example", "https://b.example"],
                      "name": "Project Pebble", "symbol": "", "survive": [0, 1, 0]})
    found = lambda u: {"source_url": u, "status": "readable", "text": TEXT}
    miss = lambda u: {"source_url": u, "status": "no_october_match"}
    w = {u: found(u) for u in f["website"][:2]}
    c = {u: (found(u) if u.endswith("b.example") else miss(u)) for u in f["website"]}
    combined, assigned = A.bounded_archive_rows(f, w, c, 1)
    assert assigned == [URL]
    combined = combined.set_index("token_id")
    assert combined["selected_archive"].to_dict() == {"a": "wayback", "b": "none", "c": "common_crawl"}
    assert combined.loc["b", "wayback_status"] == "not_assigned"
    with pytest.raises(ValueError, match="not fully checked"):
        A.bounded_archive_rows(f, {}, c, 1)
    with pytest.raises(ValueError, match="has not checked every"):
        A.bounded_archive_rows(f, w, {}, 1)


def test_verified_split_gate_counts_positive_sites_and_locks_inputs(tmp_path):
    words = ["stone", "pebble", "basalt", "marble"]
    rows = pd.DataFrame([{"token_id": f"demo:{i}", "source_url": f"https://{i}.example",
                          "host": f"{i}.example", "capture_url": REPLAY,
                          "capture_utc": "2024-10-20T00:00:00+00:00", "html_sha256": "0" * 64,
                          "survive": int(i < 52), "status": "readable",
                          "text": TEXT + " " + " ".join(words[(i >> shift) & 3] for shift in range(0, 10, 2))}
                         for i in range(200)])
    rows["text_sha256"] = rows["text"].map(lambda text: hashlib.sha256(text.encode()).hexdigest())
    cfg, prev = Config(tmp_path / "verified", val_size=40), Config(tmp_path / "prior")
    for name in ("labels.parquet", "features.parquet", "master_excerpt.parquet"):
        pd.DataFrame({"token_id": rows["token_id"]}).to_parquet(prev.cache(name), index=False)
    rows.to_parquet(cfg.cache("all_candidates_archive_rows.parquet"), index=False)
    with pytest.raises(ValueError, match="distinct positive projects"):
        A.allocate(A.verified_groups(rows.iloc[5:]), 40, 42)
    meta = A.stage(cfg, prev.root)
    assert A.stage(cfg, prev.root) == meta
    require_october_html(cfg)
    report = pd.read_csv(cfg.out_dir / "split_counts.csv").set_index("split")
    assert report.loc[["train", "val", "test"], "coins"].tolist() == [60, 40, 100]
    assert (report.loc[["train", "val", "test"], "positive_sites"].to_numpy() >= A.POSITIVE_FLOORS).all()
    (cfg.out_dir / "html_provenance.json").write_text(json.dumps(meta | {"splits_sha256": "unexpected"}))
    with pytest.raises(ValueError, match="splits.csv changed"):
        require_october_html(cfg)


def test_common_crawl_uses_index_byte_ranges_and_exact_keys(tmp_path, monkeypatch):
    file = tmp_path / "clusters.idx"
    file.write_text("a,example)/ 20241013000000\tcdx-00000.gz\t0\t123\t1\n"
                    "b,example)/zzz 20241013000000\tcdx-00000.gz\t123\t456\t2\n")
    cc = CommonCrawl(file, gap=0)
    data = gzip.compress(b'b,example)/abc 20241020000000 {"url":"https://example.b/abc"}\n'
                         b'b,example)/abcd 20241020000000 {"url":"https://example.b/abcd"}\n')

    def mock_range(path, offset, length):
        assert (path, offset, length) == (INDEX_PATH + "cdx-00000.gz", 0, 123)
        return data

    monkeypatch.setattr(cc, "get_range", mock_range)
    assert list(cc.captures(b"b,example)/abc")) == [("20241020000000", {"url": "https://example.b/abc"})]
