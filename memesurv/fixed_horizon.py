"""Two-snapshot trading-status labels and held-out comparisons (PLAN fallback b)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline

from .baseline import make_model
from .config import SNAPSHOT_DATE, Config
from .features import build_features
from .gecko_pilot import snapshot_window
from .labels import _pair_rows, summarise_snapshot
from .splits import SPLIT_COLUMNS, _merge_groups, _take_groups, load_splits, site_group
from .webtext import truncate_words

THRESHOLDS = ((50, 500), (100, 1000), (250, 2500))
PAIR_KEYS = ["chain", "match_address", "pair_address"]
PROMPTED = ("qwen_zero", "qwen_icl", "qwen_rag", "fingpt_zero")
# No dated evidence that HTML, logos, social links or WHOIS fields were all
# available in October. Use only the October market file and deployment data.
OCTOBER_FEATURES = ["chain", "age_days", "age_missing", "log_market_cap", "log_volume", "turnover"]
OCTOBER_LAST_DAY = "2024-10-31"


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def audit_html_archive(archive: Path) -> dict:
    """Count HTML member mtimes; these are not independently verified capture dates."""
    with ZipFile(archive) as bundle:
        dates = pd.Series(["%04d-%02d-%02d" % item.date_time[:3] for item in bundle.infolist()
                           if not item.is_dir() and item.filename.lower().endswith(".html")], dtype=str)
    if dates.empty:
        raise ValueError("The source archive contains no HTML files.")
    max_date = dates.max()
    return {"html_files": len(dates), "member_dates": dates.value_counts().sort_index().to_dict(),
            "latest_member_date": max_date, "archive_sha256": sha256(archive),
            "all_member_mtimes_by_october": bool(max_date <= OCTOBER_LAST_DAY)}


def require_october_html(cfg: Config) -> None:
    if cfg.demo:
        return
    audit = cfg.out_dir / "html_provenance.json"
    record = json.loads(audit.read_text()) if audit.is_file() else {}
    if (not record.get("capture_evidence")
            or record.get("text_cache_sha256") != sha256(cfg.cache("website_text.parquet"))):
        raise ValueError("October-only website inputs are not cleared. See html_provenance.json and docs/FIXED_HORIZON.md.")
    for field, name in (("manifest_sha256", "capture_manifest.parquet"), ("splits_sha256", "splits.csv"),
                        ("labels_sha256", "labels.parquet")):
        if field in record and record[field] != sha256(cfg.cache(name)):
            raise ValueError(f"The approved archive input {name} changed after validation.")
    if ("archive_policy_sha256" in record
            and record["archive_policy_sha256"] != sha256(cfg.out_dir / "archive_policy.json")):
        raise ValueError("The verified archive collection policy changed after validation.")


def read_snapshot(path: Path, cohort: pd.DataFrame) -> tuple[pd.DataFrame, tuple[pd.Timestamp, pd.Timestamp]]:
    """Validate journal coverage and replay it offline; never refetch a historical snapshot."""
    window = snapshot_window(path, cohort)
    rows, capped, singles = [], set(), set()
    with path.open() as stream:
        for line in stream:
            rec = json.loads(line)
            kind, chain, addresses, pairs = (rec[k] for k in ("kind", "chain", "addresses", "pairs"))
            if kind not in ("batch", "single") or not isinstance(pairs, list):
                raise ValueError(f"Malformed record in {path.name}.")
            if kind == "batch" and len(pairs) >= 30:
                capped.update((chain, a) for a in addresses)
            if kind == "single":
                singles.update((chain, a) for a in addresses)
            rows.extend(_pair_rows(chain, pairs, set(addresses)))
    pairs = pd.DataFrame(rows, columns=[*PAIR_KEYS, "volume_h24", "liquidity_usd", "dex"])
    pairs = pairs.drop_duplicates(PAIR_KEYS)
    if capped - singles:
        # The original collector skips single rechecks for already-qualifying tokens.
        # Their labels are safe for the standard cutoff, but not necessarily for sensitivity.
        caps = pairs.set_index(["chain", "match_address"]).index.isin(capped - singles)
        certain = pairs.loc[caps & pairs["volume_h24"].ge(250) & pairs["liquidity_usd"].ge(2500)]
        if capped - singles - set(certain[["chain", "match_address"]].itertuples(index=False, name=None)):
            raise ValueError(f"Potentially incomplete pool responses in {path.name}; cannot verify all cutoffs.")
    return pairs, window


def snapshot_status(cohort, a, b, volume=100, liquidity=1000) -> pd.DataFrame:
    """Requiring both snapshots is a trading-status rule, not a permanent failure label."""
    first = summarise_snapshot(cohort, a, volume, liquidity).set_index("token_id")
    second = summarise_snapshot(cohort, b, volume, liquidity).set_index("token_id")
    out = cohort[["token_id", "chain"]].set_index("token_id")
    out = out.join(first[["alive", "found"]].add_suffix("_a")).join(second[["alive", "found"]].add_suffix("_b"))
    out["survive"] = (out["alive_a"] & out["alive_b"]).astype(int)
    return out.reset_index()


def fixed_splits(text, master, status, seed=42, val_size=300) -> pd.DataFrame:
    """Group saved websites before splitting; stratify on the binary endpoint, not invented A–D classes."""
    frame = text.loc[text["readable"], ["token_id", "text_hash"]].merge(
        master[["token_id", "domain"]], on="token_id", validate="one_to_one")
    frame["site_group"] = [site_group(d, h) for d, h in zip(frame["domain"].fillna(""), frame["text_hash"])]
    frame["site_group"] = _merge_groups(frame)
    frame = frame.merge(status[["token_id", "survive"]], on="token_id", validate="one_to_one")
    counts = pd.crosstab(frame["site_group"], frame["survive"]).reindex(columns=[0, 1], fill_value=0)
    rng = np.random.default_rng(seed)
    val = _take_groups(counts, val_size, rng, exact=True)
    test = _take_groups(counts.drop(index=list(val)), round(len(frame) / 2), rng, exact=False)
    frame["split"] = np.select([frame["site_group"].isin(val), frame["site_group"].isin(test)],
                               ["val", "test"], default="train")
    if frame.groupby("split")["survive"].nunique().to_dict() != {"test": 2, "train": 2, "val": 2}:
        raise ValueError("The site-grouped split does not support all comparisons: one split lacks a class.")
    return frame.loc[:, list(SPLIT_COLUMNS)].sort_values("token_id")


def prepare(cfg: Config, source_cache: Path, b_journal: Path) -> None:
    """Build an isolated set of fallback artifacts; leave all legacy data and outputs alone."""
    if cfg.cache_dir.resolve() == source_cache.resolve():
        raise ValueError("Use a separate output root; do not overwrite the original cache.")
    master = pd.read_parquet(source_cache / "master.parquet")
    text = pd.read_parquet(source_cache / "website_text.parquet")
    cohort = master.loc[master["active_2024"], ["token_id", "chain", "match_address"]]
    a, a_window = read_snapshot(source_cache / "dex_a.jsonl", cohort)
    b, b_window = read_snapshot(b_journal, cohort)
    if a_window[1] >= b_window[0]:
        raise ValueError("Snapshot B must be after snapshot A.")
    old_a = pd.read_parquet(source_cache / "dex_a_pairs.parquet", columns=[*PAIR_KEYS, "volume_h24", "liquidity_usd", "dex"])
    pd.testing.assert_frame_equal(a.sort_values(PAIR_KEYS).reset_index(drop=True),
                                  old_a.sort_values(PAIR_KEYS).reset_index(drop=True), check_dtype=False)

    status = snapshot_status(cohort, a, b)
    for low, high in THRESHOLDS:
        status[f"both_{low}_{high}"] = snapshot_status(cohort, a, b, low, high)["survive"]
    split = fixed_splits(text, master, status, cfg.seed, cfg.val_size)
    if cfg.cache("splits.csv").exists():
        old_split = load_splits(cfg).sort_values("token_id").reset_index(drop=True)
        if not split.reset_index(drop=True).equals(old_split):
            raise ValueError("Preparation would change a frozen split. Use a fresh output root.")
    for tag, pairs in (("a", a), ("b", b)):
        pairs.to_parquet(cfg.cache(f"dex_{tag}_pairs.parquet"), index=False)
    status.to_parquet(cfg.cache("labels.parquet"), index=False)
    flags = status.assign(only_a=status["alive_a"] & ~status["alive_b"],
                          only_b=status["alive_b"] & ~status["alive_a"],
                          neither=~(status["alive_a"] | status["alive_b"]),
                          no_pool_either=~(status["found_a"] | status["found_b"]))
    snapshot_table = flags.groupby("chain").agg(coins=("token_id", "size"), found_a=("found_a", "sum"),
                                               found_b=("found_b", "sum"), only_a=("only_a", "sum"),
                                               only_b=("only_b", "sum"), both=("survive", "sum"),
                                               neither=("neither", "sum"), no_pool_either=("no_pool_either", "sum"))
    snapshot_table.loc["all"] = snapshot_table.sum()
    snapshot_table.to_csv(cfg.out_dir / "snapshot_status.csv")
    print(snapshot_table.to_string())
    print(f"UTC collection windows: A {a_window[0]} to {a_window[1]}; B {b_window[0]} to {b_window[1]}.")

    split.to_csv(cfg.cache("splits.csv"), index=False)
    post_entry = master["active_2024"] & master["created"].gt(pd.Timestamp(SNAPSHOT_DATE))
    # Cohort is the October market file. Dates later than its nominal Oct 15 reference
    # give an unknown age at that reference, not a known age of zero.
    master.loc[post_entry, "age_days"] = np.nan
    features = build_features(master)
    features.to_parquet(cfg.cache("features.parquet"), index=False)
    cols = ["token_id", "name", "symbol", "domain", "created"]
    master[cols].to_parquet(cfg.cache("master_excerpt.parquet"), index=False)
    text[["token_id", "text", "text_hash", "readable"]].to_parquet(cfg.cache("website_text.parquet"), index=False)
    runs = split.merge(status[["token_id", "survive"]], on="token_id", validate="one_to_one")
    split_counts = runs.groupby("split")["survive"].agg(coins="size", confirmed="sum")
    split_counts.to_csv(cfg.out_dir / "split_counts.csv")
    print(split_counts.to_string())
    eligible = runs.merge(text[["token_id", "text_hash"]], on="token_id", validate="one_to_one")
    assert eligible.groupby("text_hash")["split"].nunique().le(1).all()
    audit = status.sort_values("token_id").sample(50, random_state=cfg.seed).copy()
    audit["dexscreener_url"] = "https://dexscreener.com/" + audit["token_id"].str.replace(":", "/", n=1)
    audit["manual_source"], audit["manual_status"], audit["notes"] = "", "", ""
    if not (cfg.out_dir / "manual_audit.csv").exists():
        audit.to_csv(cfg.out_dir / "manual_audit.csv", index=False)
    counts = {
        "cohort": len(cohort), "a_pool_rows": len(a), "b_pool_rows": len(b),
        "a_utc": list(map(str, a_window)), "b_utc": list(map(str, b_window)),
        "age_unknown_after_nominal_oct15": int(post_entry.sum()),
        "status": snapshot_table.to_dict("index"), "splits": split_counts.to_dict("index"),
        "sites_crossing_splits": 0, "duplicate_text_crossing_splits": 0,
    }
    names = {"snapshot_a": source_cache / "dex_a.jsonl", "snapshot_b": b_journal,
             "master": source_cache / "master.parquet", "website_text": source_cache / "website_text.parquet"}
    counts["source_sha256"] = {name: sha256(path) for name, path in names.items()}
    (cfg.out_dir / "prepared_checks.json").write_text(json.dumps(counts, indent=2) + "\n")


def text_frame(cfg: Config) -> pd.DataFrame:
    frames = (pd.read_parquet(cfg.cache("labels.parquet"))[["token_id", "survive", "chain"]],
              pd.read_parquet(cfg.cache("website_text.parquet"))[["token_id", "text"]],
              pd.read_parquet(cfg.cache("master_excerpt.parquet"))[["token_id", "name", "symbol"]])
    out = load_splits(cfg)
    n = len(out)
    for frame in frames:
        out = out.merge(frame, on="token_id", validate="one_to_one")
    if len(out) != n:
        raise ValueError("Missing prepared inputs for split coins.")
    return out


def indicator_inputs(cfg: Config):
    status = pd.read_parquet(cfg.cache("labels.parquet"))
    master = pd.read_parquet(cfg.cache("master_excerpt.parquet"))
    features = pd.read_parquet(cfg.cache("features.parquet"))
    cohort = features.merge(status[["token_id", "survive"]], on="token_id", validate="one_to_one")
    return cohort.merge(master[["token_id", "domain"]], on="token_id", validate="one_to_one")


def october_baseline(cfg: Config) -> None:
    """Full-cohort grouped CV without any web-derived predictors."""
    cohort = indicator_inputs(cfg)
    # Groups are split metadata only. No website text or domains enter the fit.
    groups = np.asarray([site_group(d, token) for d, token in zip(cohort["domain"].fillna(""), cohort["token_id"])])
    y = cohort["survive"]
    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=cfg.seed)
    x = cohort[OCTOBER_FEATURES]
    scores, folds = np.full(len(y), np.nan), np.zeros(len(y), dtype=int)
    for fold, (train, test) in enumerate(cv.split(x, y, groups), 1):
        if set(groups[train]) & set(groups[test]) or folds[test].any():
            raise ValueError("October baseline split is not group-disjoint.")
        model = make_model(features=OCTOBER_FEATURES).fit(x.iloc[train], y.iloc[train])
        scores[test], folds[test] = model.predict_proba(x.iloc[test])[:, 1], fold
    if not np.isfinite(scores).all():
        raise ValueError("The October baseline is missing held-out scores.")
    cfg.cache_dir.mkdir(exist_ok=True)
    cohort[["token_id", "survive"]].assign(group=groups, fold=folds, score=scores).to_csv(
        cfg.cache("october_baseline_oof.csv"), index=False)
    stage1 = cfg.out_dir / "stage1"
    stage1.mkdir(exist_ok=True)
    pd.DataFrame([{"cohort": len(y), "confirmed": int(y.sum()), "cv_folds": 5,
                   "roc_auc": roc_auc_score(y, scores), "average_precision": average_precision_score(y, scores),
                   "features": ";".join(OCTOBER_FEATURES)}]).to_csv(stage1 / "october_indicators_cv.csv", index=False)


def baseline(cfg: Config) -> None:
    """Use only the verified Stage 2 train coins for indicator and text baselines."""
    require_october_html(cfg)
    cohort = indicator_inputs(cfg)
    split = load_splits(cfg)
    stage2 = split.merge(cohort, on="token_id", validate="one_to_one")
    train = stage2.loc[stage2["split"].eq("train")]
    held = stage2.loc[stage2["split"].ne("train")]
    model = make_model(features=OCTOBER_FEATURES).fit(train[OCTOBER_FEATURES], train["survive"])
    held[["token_id", "split"]].assign(score=model.predict_proba(held[OCTOBER_FEATURES])[:, 1]).to_csv(
        cfg.preds_dir / "indicators.csv", index=False)

    text = text_frame(cfg)
    train, held = text[text["split"].eq("train")], text[text["split"].ne("train")]
    model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), min_df=2),
                          LogisticRegression(class_weight="balanced", max_iter=2000))
    model.fit(train["text"].map(lambda t: truncate_words(t, cfg.max_words)), train["survive"])
    held[["token_id", "split"]].assign(score=model.predict_proba(
        held["text"].map(lambda t: truncate_words(t, cfg.max_words)))[:, 1]).to_csv(
        cfg.preds_dir / "tfidf_text.csv", index=False)


def paired_metrics(y, scores, groups, n_boot, seed):
    """Compute observed metrics and paired site-group bootstrap replications."""
    metrics = {"average_precision": average_precision_score, "roc_auc": roc_auc_score}
    actual = {m: {name: fn(y, score) for name, score in scores.items()} for m, fn in metrics.items()}
    boot = {m: {name: [] for name in scores} for m in metrics}
    rows = list(groups)
    rng = np.random.default_rng(seed)
    for _ in range(n_boot):
        idx = np.concatenate([rows[i] for i in rng.integers(len(rows), size=len(rows))])
        if np.unique(y[idx]).size < 2:
            continue
        for name, score in scores.items():
            for m, fn in metrics.items():
                boot[m][name].append(fn(y[idx], score[idx]))
    return actual, boot


def prediction_scores(path: Path, expected: pd.Series) -> pd.Series:
    """Require the full frozen row set, keeping documented scoring failures as NaN."""
    scores = pd.read_csv(path).set_index("token_id").sort_index()
    if not scores.index.equals(expected.index) or not scores["split"].equals(expected):
        raise ValueError(f"{path.name} does not have one row for every fixed val/test coin.")
    values = pd.to_numeric(scores["score"], errors="coerce")
    ok = scores["parse_ok"].eq(True) if "parse_ok" in scores else pd.Series(True, index=scores.index)
    if not values[ok].between(0, 1).all():
        raise ValueError(f"{path.name} has invalid scores without a parse-failure flag.")
    return values.where(ok)


def save_validation_choice(cfg: Config, labels, val_scores) -> dict:
    """Select model configurations on aligned validation scores before reporting test metrics."""
    ap = {name: average_precision_score(labels, val_scores[name]) for name in (*PROMPTED, "finbert")}
    prompted = max(PROMPTED, key=ap.get)
    qwen = max((name for name in PROMPTED if name.startswith("qwen")), key=ap.get)
    record = {"n_validation_compared": len(labels), "validation_positives": int(labels.sum()),
              "validation_average_precision": ap, "best_text_model": max(ap, key=ap.get),
              "best_prompted_model": prompted, "best_qwen": qwen}
    path = cfg.out_dir / "validation_choice.json"
    if path.exists() and json.loads(path.read_text()) != record:
        raise ValueError("Validation selection changed after it was locked. Keep one fixed model run.")
    path.write_text(json.dumps(record, indent=2) + "\n")
    return record


def positive_site_count(frame: pd.DataFrame, indexes) -> int:
    rows = frame.loc[indexes]
    return int(rows.loc[rows["survive"].eq(1), "site_group"].nunique())


def require_positive_sites(cfg: Config, frame, indexes, minimum, partition) -> None:
    if cfg.cache("capture_manifest.parquet").is_file():
        found = positive_site_count(frame, indexes)
        if found < minimum:
            raise ValueError(f"Only {found} positive site groups have common valid {partition} "
                             f"predictions; {minimum} required.")


def select_on_validation(cfg: Config) -> dict:
    """Record the selection without calculating or printing any test metric."""
    require_october_html(cfg)
    frame = text_frame(cfg).set_index("token_id").sort_index()
    expected = frame.loc[frame["split"].isin(["val", "test"]), "split"]
    pred = {name: prediction_scores(cfg.preds_dir / f"{name}.csv", expected).loc[expected.eq("val")]
            for name in ("indicators", "tfidf_text", *PROMPTED, "finbert")}
    val = pd.DataFrame(pred).dropna()
    labels = frame.loc[val.index, "survive"]
    if labels.nunique() != 2:
        raise ValueError("Too few valid validation scores to choose a model.")
    require_positive_sites(cfg, frame, val.index, 10, "validation")
    return save_validation_choice(cfg, labels, val)


def evaluate_body_withheld(cfg, path, expected, test_scores, frame, best):
    withheld = prediction_scores(path, expected).rename("name_only")
    common = test_scores[["indicators", best]].join(withheld, how="inner").dropna()
    if frame.loc[common.index, "survive"].nunique() != 2:
        raise ValueError("Too few common predictions for the body-withheld comparison.")
    t = frame.loc[common.index].reset_index(drop=True)
    rank = common.rank(pct=True)
    indicators = rank["indicators"]
    scores = {"indicators_plus_identity": ((indicators + rank["name_only"]) / 2).to_numpy(),
              "indicators_plus_full_text": ((indicators + rank[best]) / 2).to_numpy()}
    actual, samples = paired_metrics(t["survive"].to_numpy(), scores, t.groupby("site_group").indices.values(),
                                     cfg.n_boot, cfg.seed)
    report = []
    old, new = scores
    for metric, values in actual.items():
        delta = np.subtract(samples[metric][new], samples[metric][old])
        if not len(delta):
            raise ValueError("No usable site-group bootstrap resamples for the body-withheld check.")
        lo, hi = np.percentile(delta, [2.5, 97.5])
        report.append({"model": best, "metric": metric, "n_test": len(t), "confirmed_test": int(t["survive"].sum()),
                       "n_expected_test": int(expected.eq("test").sum()),
                       "positive_test_sites": positive_site_count(frame, common.index),
                       "bootstrap_attempts": cfg.n_boot, "bootstrap_resamples": len(delta),
                       "n_missing_name_only": len(test_scores) - len(t), "identity_only": values[old],
                       "with_body": values[new], "difference": values[new] - values[old],
                       "difference_lo": lo, "difference_hi": hi})
    pd.DataFrame(report).to_csv(cfg.out_dir / "website_body_ablation.csv", index=False)


def evaluate(cfg: Config) -> pd.DataFrame:
    """Compare aligned held-out files; report failed scores and resample paired test site groups."""
    require_october_html(cfg)
    frame = text_frame(cfg).set_index("token_id").sort_index()
    expected = frame.loc[frame["split"].isin(["val", "test"]), "split"]
    pred = {}
    failures = {}
    for p in sorted(cfg.preds_dir.glob("*.csv")):
        pred[p.stem] = prediction_scores(p, expected)
        failures[p.stem] = int(pred[p.stem].loc[expected.eq("test")].isna().sum())
    if "indicators" not in pred or "tfidf_text" not in pred:
        raise ValueError("Run the CPU baselines before evaluation.")
    all_scores = pd.DataFrame(pred).dropna()
    eligible_split = expected.reindex(all_scores.index)
    val = eligible_split.eq("val")
    test = ~val
    validation_labels = frame.loc[all_scores.index[val], "survive"]
    if validation_labels.nunique() < 2 or frame.loc[all_scores.index[test], "survive"].nunique() < 2:
        raise ValueError("Too few common valid predictions for a paired comparison.")
    complete = set((*PROMPTED, "finbert")).issubset(pred)
    if complete:
        require_positive_sites(cfg, frame, all_scores.index[val], 10, "validation")
        require_positive_sites(cfg, frame, all_scores.index[test], 20, "test")
    choice = save_validation_choice(cfg, validation_labels, all_scores.loc[val]) if complete else None
    best = choice["best_text_model"] if choice else None
    ranks = all_scores.groupby(eligible_split).rank(pct=True)
    trials = [("Q1 benchmark", "indicators", "indicators_plus_tfidf"),
              ("Q2", "qwen_zero", "fingpt_zero"),
              ("Q3", "qwen_zero", "qwen_icl"), ("Q3", "qwen_zero", "qwen_rag")]
    all_scores["indicators_plus_tfidf"] = (ranks["indicators"] + ranks["tfidf_text"]) / 2
    if best:
        all_scores["indicators_plus_lm"] = (ranks["indicators"] + ranks[best]) / 2
        trials.append(("Q1", "indicators", "indicators_plus_lm"))
    if choice:
        trials.append(("Q2 fine-tuning", choice["best_qwen"], "finbert"))

    x = all_scores.loc[test]
    t = frame.loc[x.index].reset_index(drop=True)
    y = t["survive"].to_numpy()
    actual, boot = paired_metrics(y, {name: x[name].to_numpy() for name in x},
                                  t.groupby("site_group").indices.values(), cfg.n_boot, cfg.seed)
    n_boot = len(boot["roc_auc"]["indicators"])
    if not n_boot:
        raise ValueError("No usable bootstrap resamples.")
    rows = []
    expected_test = int(expected.eq("test").sum())
    scope = {"test_coins": len(y), "frozen_test_coins": expected_test, "test_positives": int(y.sum()),
             "test_positive_rate": float(y.mean()), "test_positive_sites": positive_site_count(frame, x.index),
             "common_score_subset": len(y) != expected_test, "all_planned_models_present": complete,
             "exploratory_under_30_test_positive_sites": positive_site_count(frame, x.index) < 30,
             "validation_coins_compared": len(validation_labels)}
    (cfg.out_dir / "evaluation_scope.json").write_text(json.dumps(scope, indent=2) + "\n")
    model_rows = []
    for name in x:
        row = {"model": name, "n_test": len(y), "n_expected_test": expected_test,
               "confirmed_test": int(y.sum()), "n_parse_failed": failures.get(name)}
        for m in actual:
            lo, hi = np.percentile(boot[m][name], [2.5, 97.5])
            row.update({m: actual[m][name], f"{m}_lo": lo, f"{m}_hi": hi})
        model_rows.append(row)
    pd.DataFrame(model_rows).to_csv(cfg.out_dir / "model_metrics.csv", index=False)
    for rq, old, new in trials:
        for m in actual:
            row = {"question": rq, "reference": old, "variant": new, "metric": m,
                   "n_test": len(y), "n_expected_test": expected_test, "confirmed_test": int(y.sum()),
                   "bootstrap_resamples": n_boot}
            if old in x and new in x:
                lo, hi = np.percentile(np.subtract(boot[m][new], boot[m][old]), [2.5, 97.5])
                row.update(status="available", reference_score=actual[m][old], variant_score=actual[m][new],
                           difference=actual[m][new] - actual[m][old], difference_lo=lo, difference_hi=hi)
            else:
                row.update(status="awaiting model predictions")
            rows.append(row)
    if not best:
        rows.append({"question": "Q1", "reference": "indicators", "variant": "indicators_plus_lm",
                     "status": "awaiting model predictions"})
    else:
        (cfg.out_dir / "selected_text_model.txt").write_text(best + "\n")
        prompted = choice["best_prompted_model"]
        (cfg.out_dir / "selected_prompted_model.txt").write_text(prompted + "\n")
        no_body = cfg.root / "name_only" / "outputs" / "predictions" / f"{best}.csv"
        if no_body.is_file():
            evaluate_body_withheld(cfg, no_body, expected, x, frame, best)
        masked = cfg.root / "masked" / "outputs" / "predictions" / f"{prompted}.csv"
        if masked.is_file():
            mask_scores = prediction_scores(masked, expected).dropna()
            sub = x[[prompted]].join(mask_scores.rename("masked"), how="inner")
            mt = frame.loc[sub.index].reset_index()
            if mt["survive"].nunique() == 2:
                observed, mb = paired_metrics(mt["survive"].to_numpy(), {c: sub[c].to_numpy() for c in sub},
                                              mt.groupby("site_group").indices.values(), cfg.n_boot, cfg.seed)
                out = []
                for m, row in observed.items():
                    ci = np.percentile(np.subtract(mb[m]["masked"], mb[m][prompted]), [2.5, 97.5])
                    out.append({"model": prompted, "metric": m, "n_test": len(mt), "unmasked": row[prompted],
                                "n_expected_test": expected_test, "confirmed_test": int(mt["survive"].sum()),
                                "positive_test_sites": positive_site_count(frame, sub.index),
                                "bootstrap_attempts": cfg.n_boot, "bootstrap_resamples": len(mb[m][prompted]),
                                "masked": row["masked"], "difference": row["masked"] - row[prompted],
                                "difference_lo": ci[0], "difference_hi": ci[1]})
                pd.DataFrame(out).to_csv(cfg.out_dir / "name_masking.csv", index=False)
    report = pd.DataFrame(rows)
    report.to_csv(cfg.out_dir / "results.csv", index=False)
    sensitivity = pd.read_parquet(cfg.cache("labels.parquet")).set_index("token_id").loc[x.index]
    out = []
    for volume, liquidity in THRESHOLDS:
        status = sensitivity[f"both_{volume}_{liquidity}"]
        for name in x:
            out.append({"volume": volume, "liquidity": liquidity, "model": name, "n_test": len(status),
                        "confirmed_test": int(status.sum()), "roc_auc": roc_auc_score(status, x[name])
                        if status.nunique() == 2 else np.nan, "average_precision": average_precision_score(status, x[name])
                        if status.nunique() == 2 else np.nan})
    pd.DataFrame(out).to_csv(cfg.out_dir / "fixed_horizon_sensitivity.csv", index=False)
    print(report.to_string(index=False))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step", choices=["prepare", "check-html", "october-baseline", "baseline", "select", "evaluate"])
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--source-cache", type=Path)
    p.add_argument("--snapshot-b", type=Path)
    p.add_argument("--html-archive", type=Path)
    args = p.parse_args()
    if args.step == "prepare":
        if args.source_cache is None or args.snapshot_b is None:
            p.error("prepare requires --source-cache and --snapshot-b")
        prepare(Config(args.root), args.source_cache, args.snapshot_b)
    elif args.step == "check-html":
        if args.html_archive is None:
            p.error("check-html requires --html-archive")
        audit = audit_html_archive(args.html_archive)
        print(json.dumps(audit, indent=2))
        (Config(args.root).out_dir / "html_archive_audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    elif args.step == "october-baseline":
        october_baseline(Config(args.root))
    elif args.step == "baseline":
        baseline(Config(args.root))
    elif args.step == "select":
        print(json.dumps(select_on_validation(Config(args.root)), indent=2))
    else:
        evaluate(Config(args.root))
