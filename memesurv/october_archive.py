"""Recover independently dated Wayback HTML without fetching any live project site."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import re
import shutil
import time
from datetime import timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import numpy as np
import pandas as pd
import requests
from scipy.optimize import Bounds, LinearConstraint, milp

from .config import Config
from .fixed_horizon import sha256
from .splits import SPLIT_COLUMNS, _merge_groups, load_splits, site_group
from .webtext import html_to_text, is_readable, truncate_words

MONTH = "202410"
INDEX = "https://archive.org/wayback/available"
REPLAY = "https://web.archive.org"
REPLAY_PATH = re.compile(r"^/web/(202410\d{8})(?:[a-z]+_)?/(https?://.+)$", re.I)
MAX_HTML_BYTES = 2 * 1024 * 1024
MIN_POSITIVE_GROUPS = 50
PARTITIONS = ("train", "val", "test")
POSITIVE_FLOORS = (20, 10, 20)


def project_host(url: str) -> str:
    try:
        parsed = urlsplit(url)
        if parsed.scheme in ("http", "https") and not parsed.username and not parsed.password:
            return (parsed.hostname or "").lower().removeprefix("www.").rstrip(".")
    except ValueError:
        pass
    return ""


def replay_ref(url: str, host: str):
    """Accept a replay ref only for the October archive and the original project host."""
    s = urlsplit(url)
    if s.hostname != "web.archive.org" or s.netloc not in ("web.archive.org", "web.archive.org:443"):
        return
    match = REPLAY_PATH.fullmatch(s.path)
    if match and project_host(match[2]) == host:
        target = match[2] + ("?" + s.query if s.query else "")
        return match[1], f"{REPLAY}/web/{match[1]}id_/{quote(target, safe=':/?%&=+;,@[]')}"


def named_project(text: str, name: str | None, symbol: str | None) -> bool:
    terms = [x.strip() for x in (name, symbol) if isinstance(x, str) and len(x.strip()) >= 3]
    return any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I) for term in terms)


class Wayback:
    def __init__(self, session=None, gap=2.0):
        self.session = session if session is not None else requests.Session()
        self.next_request = 0.0
        self.gap = gap

    def get(self, url, **kwargs):
        time.sleep(max(0, self.next_request - time.monotonic()))
        self.next_request = time.monotonic() + self.gap
        response = self.session.get(url, timeout=14, allow_redirects=False, **kwargs)
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            response.close()
            detail = f" Retry-After: {retry_after}." if retry_after else ""
            raise RuntimeError(f"Wayback rate limit reached.{detail} Resume later from the journal.")
        return response

    def capture(self, url: str) -> dict:
        host = project_host(url)
        if not host:
            return {"status": "invalid_source_url"}
        refs = []
        # If the closest capture to midmonth falls outside October, the far
        # endpoint can still find a capture at the other end of the month.
        for anchor in (MONTH + "15", MONTH + "01", MONTH + "31"):
            with self.get(INDEX, params={"url": url, "timestamp": anchor}) as resp:
                if resp.status_code != 200:
                    return {"status": "index_http_error", "http": resp.status_code}
                closest = resp.json().get("archived_snapshots", {}).get("closest", {})
            if not closest:
                break
            stamp = str(closest.get("timestamp", ""))
            ref = replay_ref(closest.get("url", ""), host)
            if ref and ref[0] == stamp and closest.get("available") and closest.get("status") == "200":
                refs.append(ref[1])
                break
        if not refs:
            return {"status": "no_october_match"}
        url = refs[0]
        for _ in range(4):
            with self.get(url, stream=True) as resp:
                if resp.is_redirect:
                    ref = replay_ref(urljoin(url, resp.headers["Location"]), host)
                    if not ref:
                        return {"status": "redirect_outside_verified_project"}
                    url = ref[1]
                    continue
                if resp.status_code != 200:
                    return {"status": "replay_http_error", "http": resp.status_code}
                memento = resp.headers.get("Memento-Datetime")
                when = parsedate_to_datetime(memento) if memento else None
                when = when.astimezone(timezone.utc) if when and when.tzinfo else None
                if not when or when.strftime("%Y%m") != MONTH or "text/html" not in resp.headers.get(
                        "Content-Type", "").lower():
                    return {"status": "not_october_html"}
                raw = bytearray()
                for chunk in resp.iter_content(chunk_size=64 * 1024):
                    if len(raw) + len(chunk) > MAX_HTML_BYTES:
                        return {"status": "html_too_large"}
                    raw.extend(chunk)
                try:
                    html = raw.decode(resp.encoding or "utf-8", errors="replace")
                except LookupError:
                    html = raw.decode("utf-8", errors="replace")
                text = truncate_words(html_to_text(html), 1200)
                ok, why = is_readable(text, 40)
                evidence = {"capture_url": url, "capture_utc": when.isoformat(),
                            "html_sha256": hashlib.sha256(raw).hexdigest()}
                return {"status": "readable" if ok else why, **evidence,
                        **({"text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest()} if ok else {})}
        return {"status": "redirect_loop"}


def candidates(previous: Path, source_cache: Path) -> pd.DataFrame:
    prior_split = pd.read_csv(previous / "cache" / "splits.csv", usecols=["token_id"])
    labels = pd.read_parquet(previous / "cache" / "labels.parquet", columns=["token_id", "survive"])
    master = pd.read_parquet(source_cache / "master.parquet", columns=["token_id", "name", "symbol", "website"])
    return prior_split.merge(labels, validate="one_to_one").merge(master, validate="one_to_one").sort_values("token_id")


def ranked_candidates(frame: pd.DataFrame, positive_gate: bool, seed: int = 42) -> pd.DataFrame:
    """The gate probes coverage only; a full collection does not select on label."""
    if positive_gate:
        frame = frame.loc[frame["survive"].eq(1)]
    return frame.sample(frac=1, random_state=seed)


def read_journal(path: Path, allow_open_tail=False) -> dict:
    """Snapshot a journal, ignoring only a final, still-being-written record if requested."""
    saved = {}
    if path.is_file():
        with path.open() as stream:
            for line in stream:
                if not line.strip():
                    continue
                if allow_open_tail and not line.endswith("\n"):
                    break
                row = json.loads(line)
                saved[row["source_url"]] = row
    return saved


def collect(frame, path: Path, client=None, limit=None, retry_errors=False, seeds=()) -> pd.DataFrame:
    client = client if client is not None else Wayback()
    saved = {}
    for seed in seeds:
        saved.update(read_journal(seed))
    saved.update(read_journal(path))
    def pending_url(url):
        if url not in saved:
            return True
        r = saved[url]
        return retry_errors and (r["status"] == "request_error" or r.get("http") in (408, 500, 502, 503, 504))

    pending = [url for url in dict.fromkeys(frame["website"].fillna("")) if pending_url(url)]
    if limit is not None:
        pending = pending[:limit]
    with path.open("a") as stream:
        for i, url in enumerate(pending, 1):
            try:
                result = client.capture(url)
            except (requests.RequestException, ValueError, OSError) as exc:
                result = {"status": "request_error", "error_type": type(exc).__name__}
            result["source_url"] = url
            saved[url] = result
            stream.write(json.dumps(result) + "\n")
            stream.flush()
            if i % 20 == 0 or i == len(pending):
                print(f"Archive URLs checked this run: {i}/{len(pending)}", flush=True)
    return archive_rows(frame, saved)


def archive_rows(frame: pd.DataFrame, saved: dict) -> pd.DataFrame:
    """Apply the project test per coin, even when several coins share the URL."""
    out = frame.copy()
    out["source_url"] = out["website"].fillna("")
    out["host"] = out["source_url"].map(project_host)
    out = out.merge(pd.DataFrame(list(saved.values())) if saved else
                    pd.DataFrame(columns=["source_url", "status"]), on="source_url", how="left", validate="many_to_one")
    out["status"] = out["status"].fillna("not_checked")
    if "text" not in out:
        out["text"] = ""
    out["text"] = out["text"].fillna("")
    hits = out["status"].eq("readable")
    match = pd.Series([named_project(text, name, symbol) for text, name, symbol in
                       out[["text", "name", "symbol"]].itertuples(index=False, name=None)], index=out.index)
    out.loc[hits & ~match, "status"] = "project_match_unconfirmed"
    out.loc[~out["status"].eq("readable"), "text"] = ""
    return out


def prefetch_common_crawl(cfg: Config, previous: Path, source_cache: Path, limit=None) -> None:
    """Warm the fallback cache without changing source priority or the final cohort."""
    from .commoncrawl_october import CommonCrawl

    frame = ranked_candidates(candidates(previous, source_cache), False, cfg.seed)
    # Snapshot the active Wayback journal just once. Check unresolved sites with the
    # other provider while Wayback continues; final selection still prefers Wayback.
    wayback = archive_rows(frame, read_journal(cfg.cache("wayback_url_journal.jsonl"), allow_open_tail=True))
    unresolved = frame[~frame["token_id"].isin(wayback.loc[wayback["status"].eq("readable"), "token_id"])]
    with cfg.cache("commoncrawl.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rows = collect(unresolved, cfg.cache("commoncrawl_prefetch.jsonl"),
                       CommonCrawl(cfg.cache("cc-october-cluster.idx")), limit=limit,
                       seeds=(cfg.cache("commoncrawl_url_journal.jsonl"),))
    coverage = rows.groupby(["survive", "status"]).size().rename("coins").reset_index()
    coverage.to_csv(cfg.out_dir / "commoncrawl_prefetch_coverage.csv", index=False)
    print(coverage.to_string(index=False))


def finish_common_crawl(cfg: Config, previous: Path, source_cache: Path) -> None:
    """Search every candidate in Common Crawl, retaining the fallback caches."""
    from .commoncrawl_october import CommonCrawl

    frame = ranked_candidates(candidates(previous, source_cache), False, cfg.seed)
    with cfg.cache("commoncrawl.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        rows = collect(frame, cfg.cache("commoncrawl_full.jsonl"), CommonCrawl(cfg.cache("cc-october-cluster.idx")),
                       retry_errors=True, seeds=(cfg.cache("commoncrawl_url_journal.jsonl"),
                                                 cfg.cache("commoncrawl_prefetch.jsonl")))
    rows.to_parquet(cfg.cache("all_candidates_commoncrawl_complete.parquet"), index=False)
    print(rows.groupby(["survive", "status"]).size().to_string())


def bounded_archive_rows(frame, wayback, common_crawl, wayback_limit):
    """Use Wayback only in a fully searched, outcome-independent URL tranche."""
    ordered_urls = list(dict.fromkeys(frame["website"].fillna("")))
    if not 0 < wayback_limit < len(ordered_urls):
        raise ValueError("The Wayback tranche must be a nonempty prefix smaller than the full candidate set.")
    assigned = ordered_urls[:wayback_limit]
    if set(assigned) - wayback.keys():
        raise ValueError("The Wayback tranche was not fully checked.")
    if set(ordered_urls) - common_crawl.keys():
        raise ValueError("Common Crawl has not checked every candidate URL.")
    w = archive_rows(frame, {url: wayback[url] for url in assigned})
    c = archive_rows(frame, common_crawl)
    w["wayback_status"] = w["status"].replace("not_checked", "not_assigned")
    c["commoncrawl_status"] = c["status"]
    use_wayback = w["status"].eq("readable")
    w["selected_archive"], c["selected_archive"] = "wayback", c["status"].eq("readable").map(
        {True: "common_crawl", False: "none"})
    combined = pd.concat([w.loc[use_wayback], c.loc[~use_wayback]], ignore_index=True)
    combined["wayback_status"] = combined["token_id"].map(w.set_index("token_id")["wayback_status"])
    combined["commoncrawl_status"] = combined["token_id"].map(c.set_index("token_id")["commoncrawl_status"])
    return combined, assigned


def finish_bounded(cfg: Config, previous: Path, source_cache: Path, wayback_limit: int) -> dict:
    """Freeze the collection policy before staging or scoring any model."""
    frame = ranked_candidates(candidates(previous, source_cache), False, cfg.seed)
    wayback = read_journal(cfg.cache("wayback_url_journal.jsonl"), allow_open_tail=True)
    common_crawl = {}
    for name in ("commoncrawl_url_journal.jsonl", "commoncrawl_prefetch.jsonl", "commoncrawl_full.jsonl"):
        common_crawl.update(read_journal(cfg.cache(name)))
    combined, assigned = bounded_archive_rows(frame, wayback, common_crawl, wayback_limit)
    if (cfg.out_dir / "html_provenance.json").exists():
        raise ValueError("The verified text inputs are already frozen.")
    tranche = cfg.cache("assigned_wayback_urls.csv")
    pd.Series(assigned, name="source_url").to_csv(tranche, index=False)
    policy = {"candidate_urls": int(combined["source_url"].nunique()), "common_crawl": "all candidate URLs",
              "wayback": f"first {wayback_limit} distinct URLs in the full seed-{cfg.seed} order",
              "wayback_tranche_sha256": sha256(tranche),
              "preference": "readable Wayback on the assigned tranche; otherwise readable Common Crawl",
              "archive_errors": {"common_crawl": int(combined["commoncrawl_status"].eq("request_error").sum()),
                                 "wayback": int(combined["wayback_status"].isin(
                                     ["request_error", "index_http_error", "replay_http_error"]).sum())}}
    (cfg.out_dir / "archive_policy.json").write_text(json.dumps(policy, indent=2) + "\n")
    combined.groupby(["survive", "selected_archive"]).size().rename("coins").to_csv(
        cfg.out_dir / "archive_source_counts.csv")
    combined.to_parquet(cfg.cache("all_candidates_archive_rows.parquet"), index=False)
    return report_coverage(cfg, combined, "all_candidates")


def verified_groups(rows):
    frame = rows.loc[rows["status"].eq("readable")].sort_values("token_id").copy()
    # Group both by hosted project and by duplicate normalized model text.
    frame["text_hash"] = frame["text"].map(lambda t: hashlib.sha256(re.sub(
        "[^a-z ]", "", truncate_words(t, 350).lower()).encode()).hexdigest())
    frame["site_group"] = [site_group(host, text_hash) for host, text_hash in
                           zip(frame["host"], frame["text_hash"])]
    return frame.assign(site_group=_merge_groups(frame))


def allocate(frame: pd.DataFrame, val_size: int, seed: int) -> pd.DataFrame:
    """Whole-site balanced assignment with floors on positive site groups, not only coin counts."""
    counts = pd.crosstab(frame["site_group"], frame["survive"]).reindex(columns=[0, 1], fill_value=0)
    if int(counts[1].gt(0).sum()) < MIN_POSITIVE_GROUPS:
        raise ValueError("Too few distinct positive projects for the predeclared split.")
    test_size = round(len(frame) / 2)
    targets = np.array([len(frame) - val_size - test_size, val_size, test_size])
    if min(targets) <= 0:
        raise ValueError("Too few readable sites for the planned validation and test sizes.")
    profiles = counts.groupby([0, 1], sort=True).groups
    p = np.asarray(list(profiles), dtype=float).T
    n_group = np.array([len(v) for v in profiles.values()])
    # Three assignment counts per interchangeable site profile. The remaining
    # variables hold absolute distances from the expected label ratios and sizes.
    k = len(profiles)
    n = 3 * k
    eye = np.eye(3)
    sizes = np.kron(eye, p.sum(axis=0))
    positives = np.kron(eye, p[1])
    target_pos = targets * counts[1].sum() / len(frame)
    balance = np.vstack([sizes, positives])
    normalizers = np.r_[targets, np.maximum(1, target_pos)]
    target = np.r_[targets, target_pos]
    zeros = np.zeros((8, 12))
    constraints = [
        LinearConstraint(np.hstack([np.tile(np.eye(k), 3), np.zeros((k, 12))]), n_group, n_group),
        LinearConstraint(np.hstack([balance, np.eye(6), -np.eye(6)]), target, target),
        LinearConstraint(np.hstack([np.vstack([np.kron(eye, p[1] > 0), np.kron(eye, p[0] > 0),
                                               sizes[1:2], sizes[2:3]]), zeros]),
                         [*POSITIVE_FLOORS, 1, 1, 1, val_size, max(1, test_size - 1)],
                         [np.inf] * 6 + [val_size, test_size + 1]),
    ]
    fit = milp(np.r_[np.zeros(n), 1 / normalizers, 1 / normalizers],
               integrality=np.r_[np.ones(n), np.zeros(12)],
               bounds=Bounds(0, np.r_[np.tile(n_group, 3), np.full(12, np.inf)]), constraints=constraints)
    if not fit.success:
        raise ValueError("No grouped split satisfies the class and size floors.")
    group_split = {}
    rng = np.random.default_rng(seed)
    for groups, allocation in zip(profiles.values(), np.rint(fit.x[:n]).astype(int).reshape(3, k).T):
        for split, members in zip(PARTITIONS, np.split(rng.permutation(groups.to_numpy()), np.cumsum(allocation)[:-1])):
            group_split.update(dict.fromkeys(members, split))
    return frame.assign(split=frame["site_group"].map(group_split))


def stage(cfg: Config, previous: Path) -> dict:
    """Create model inputs only from a completed, usable recovery, in a separate root."""
    rows = pd.read_parquet(cfg.cache("all_candidates_archive_rows.parquet"))
    if rows["status"].eq("not_checked").any():
        raise ValueError("Archive collection is not complete; cannot freeze a text split.")
    eligible = verified_groups(rows)
    stamps = pd.to_datetime(eligible["capture_utc"], utc=True, errors="coerce")
    if (not stamps.dt.strftime("%Y%m").eq(MONTH).all()
            or not eligible["html_sha256"].str.fullmatch(r"[0-9a-f]{64}").fillna(False).all()
            or not eligible["text_sha256"].eq(eligible["text"].map(
                lambda text: hashlib.sha256(text.encode()).hexdigest())).all()):
        raise ValueError("An eligible page lacks matching verification evidence.")
    split = allocate(eligible, cfg.val_size, cfg.seed)
    control = split.loc[:, list(SPLIT_COLUMNS)].sort_values("token_id").reset_index(drop=True)
    text = split[["token_id", "text", "text_hash"]].assign(readable=True).reset_index(drop=True)
    if cfg.cache("splits.csv").is_file() and not control.equals(load_splits(cfg)):
        raise ValueError("Recovered pages would change a frozen split; use another new root.")
    output = cfg.cache("website_text.parquet")
    provenance = cfg.out_dir / "html_provenance.json"
    if provenance.exists():
        approved = json.loads(provenance.read_text())
        current = pd.read_parquet(output)
        if not current.equals(text):
            raise ValueError("Recovered pages would change a frozen text cache.")
        return approved
    control.to_csv(cfg.cache("splits.csv"), index=False)
    text.to_parquet(output, index=False)
    evidence = cfg.cache("capture_manifest.parquet")
    split[["token_id", "source_url", "capture_url", "capture_utc", "html_sha256", "text_sha256"]].to_parquet(
        evidence, index=False)
    for name in ("labels.parquet", "features.parquet", "master_excerpt.parquet"):
        shutil.copyfile(previous / "cache" / name, cfg.cache(name))
    split_summary = split.groupby("split")["survive"].agg(coins="size", confirmed="sum")
    split_summary["positive_sites"] = split.loc[split["survive"].eq(1)].groupby("split")["site_group"].nunique()
    split_summary.to_csv(cfg.out_dir / "split_counts.csv")
    print(split_summary.to_string())
    metadata = {"capture_evidence": "cache/capture_manifest.parquet: October UTC Memento or WARC capture evidence",
                "manifest_sha256": sha256(evidence), "text_cache_sha256": sha256(output),
                "splits_sha256": sha256(cfg.cache("splits.csv")),
                "labels_sha256": sha256(cfg.cache("labels.parquet")), "n_verified": len(split),
                "exploratory_under_30_test_positives": int(split_summary.loc["test", "positive_sites"]) < 30}
    policy = cfg.out_dir / "archive_policy.json"
    if policy.is_file():
        metadata["archive_policy_sha256"] = sha256(policy)
    provenance.write_text(json.dumps(metadata, indent=2) + "\n")
    return metadata


def run(cfg, previous, source_cache, positive_gate=False, limit=None, retry_errors=False, common_crawl=False,
        wayback_gap=2.0):
    frame = ranked_candidates(candidates(previous, source_cache), positive_gate, cfg.seed)
    name = "positive_gate" if positive_gate else "all_candidates"
    if common_crawl:
        from .commoncrawl_october import CommonCrawl

        previous_rows = pd.read_parquet(cfg.cache(f"{name}_archive_rows.parquet"))
        unresolved = frame[~frame["token_id"].isin(previous_rows.loc[previous_rows["status"].eq("readable"), "token_id"])]
        with cfg.cache("commoncrawl.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            backup = collect(unresolved, cfg.cache("commoncrawl_url_journal.jsonl"),
                             CommonCrawl(cfg.cache("cc-october-cluster.idx")), limit, retry_errors,
                             seeds=(cfg.cache("commoncrawl_prefetch.jsonl"),))
        backup.to_parquet(cfg.cache(f"{name}_commoncrawl_rows.parquet"), index=False)
        recovered = backup[backup["status"].eq("readable")]
        rows = pd.concat([previous_rows[~previous_rows["token_id"].isin(recovered["token_id"])], recovered],
                         ignore_index=True)
    else:
        rows = collect(frame, cfg.cache("wayback_url_journal.jsonl"), Wayback(gap=wayback_gap),
                       limit=limit, retry_errors=retry_errors)
    rows.to_parquet(cfg.cache(f"{name}_archive_rows.parquet"), index=False)
    return report_coverage(cfg, rows, name)


def report_coverage(cfg, rows, name):
    coverage = rows.groupby(["survive", "status"]).size().rename("coins").reset_index()
    coverage.to_csv(cfg.out_dir / f"{name}_archive_coverage.csv", index=False)
    by_chain = rows.assign(chain=rows["token_id"].str.split(":", n=1).str[0]).groupby(
        ["chain", "survive", "status"]).size().rename("coins").reset_index()
    by_chain.to_csv(cfg.out_dir / f"{name}_archive_coverage_by_chain.csv", index=False)
    verified = verified_groups(rows)
    n_pos = verified.loc[verified["survive"].eq(1), "site_group"].nunique()
    summary = {"mode": name, "candidates": len(rows), "checked": int(rows["status"].ne("not_checked").sum()),
               "usable_text": len(verified), "positive_site_groups": n_pos,
               "minimum_positive_site_groups": MIN_POSITIVE_GROUPS, "passes_floor": n_pos >= MIN_POSITIVE_GROUPS}
    (cfg.out_dir / f"{name}_archive_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(coverage.to_string(index=False))
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--previous", type=Path, required=True)
    p.add_argument("--source-cache", type=Path, required=True)
    p.add_argument("--positive-gate", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument("--retry-errors", action="store_true", help="Retry transient errors in a separate invocation.")
    p.add_argument("--wayback-gap", type=float, default=2., help="Minimum seconds between Wayback requests (at least 2).")
    p.add_argument("--common-crawl", action="store_true", help="Try the October Common Crawl on unresolved URLs.")
    p.add_argument("--prefetch", action="store_true", help="Warm the Common Crawl fallback during Wayback collection.")
    p.add_argument("--finish-common-crawl", action="store_true", help="Complete Common Crawl coverage of all candidates.")
    p.add_argument("--bounded-wayback", type=int,
                   help="Merge completed caches using only the specified initial Wayback tranche.")
    p.add_argument("--stage", action="store_true", help="Freeze the verified model split after a complete collection.")
    args = p.parse_args()
    if not np.isfinite(args.wayback_gap) or args.wayback_gap < 2:
        p.error("--wayback-gap must be at least 2 seconds.")
    if args.root.resolve() == args.previous.resolve():
        p.error("Use a new root; do not change the provisional website split or outputs.")
    if args.finish_common_crawl:
        finish_common_crawl(Config(args.root), args.previous, args.source_cache)
    elif args.bounded_wayback is not None:
        finish_bounded(Config(args.root), args.previous, args.source_cache, args.bounded_wayback)
    elif args.prefetch:
        if args.stage or args.common_crawl or args.positive_gate:
            p.error("--prefetch is a separate mode for all candidates.")
        prefetch_common_crawl(Config(args.root), args.previous, args.source_cache, args.limit)
    elif args.stage:
        stage(Config(args.root), args.previous)
    else:
        run(Config(args.root), args.previous, args.source_cache, args.positive_gate, args.limit,
            args.retry_errors, args.common_crawl, args.wayback_gap)
