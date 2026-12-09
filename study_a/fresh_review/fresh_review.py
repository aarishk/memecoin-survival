"""Fresh independent review of the completed AMD Q1-Q3 run (November status prediction).

Reads only the copied run folder (verified-amd/). Does not import memesurv. AP and AUROC are
implemented here; sklearn is used only as a cross-check. The paired site-group bootstrap follows
the documented method (seed 42, resample site groups, skip one-class resamples, percentile CI),
and is repeated with an independent seed to check that conclusions do not depend on the seed.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.metrics import average_precision_score, roc_auc_score

HERE = Path(__file__).resolve().parent
RUN = HERE / "verified-amd"
OUT = HERE / "fresh_review"
CORE = ("finbert", "fingpt_zero", "indicators", "qwen_icl", "qwen_rag", "qwen_zero", "tfidf_text")
PROMPTED = ("qwen_zero", "qwen_icl", "qwen_rag", "fingpt_zero")
N_BOOT, SEED, ALT_SEED = 2000, 42, 20261125


def ap(y, s):
    order = np.argsort(-s, kind="mergesort")
    ys, ss = y[order], s[order]
    last = np.r_[np.flatnonzero(np.diff(ss)), len(ys) - 1]
    tp = np.cumsum(ys)[last]
    fp = last + 1 - tp
    recall = tp / tp[-1]
    return float(np.sum(np.diff(np.r_[0.0, recall]) * tp / (tp + fp)))


def auroc(y, s):
    r = rankdata(s)
    n1 = int(y.sum())
    n0 = len(y) - n1
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


METRICS = {"average_precision": ap, "roc_auc": auroc}
SKLEARN = {"average_precision": average_precision_score, "roc_auc": roc_auc_score}


def paired(y, scores, groups, seed):
    rows = [np.asarray(g) for g in groups]
    rng = np.random.default_rng(seed)
    boot = {m: {k: [] for k in scores} for m in METRICS}
    for _ in range(N_BOOT):
        idx = np.concatenate([rows[i] for i in rng.integers(len(rows), size=len(rows))])
        if np.unique(y[idx]).size < 2:
            continue
        for k, s in scores.items():
            for m, fn in METRICS.items():
                boot[m][k].append(fn(y[idx], s[idx]))
    return boot


def ci(values):
    lo, hi = np.percentile(values, [2.5, 97.5])
    return float(lo), float(hi)


def load_scores(path, expected):
    p = pd.read_csv(path).set_index("token_id").sort_index()
    assert p.index.equals(expected.index), f"{path.name}: row set differs from frozen val/test coins"
    assert p["split"].equals(expected), f"{path.name}: split column differs"
    v = pd.to_numeric(p["score"], errors="coerce")
    ok = p["parse_ok"].eq(True) if "parse_ok" in p else pd.Series(True, index=p.index)
    assert v[ok].between(0, 1).all(), f"{path.name}: out-of-range score"
    return v.where(ok), int((~ok).sum())


def main():
    OUT.mkdir(exist_ok=True)
    splits = pd.read_csv(RUN / "cache" / "splits.csv")
    labels = pd.read_parquet(RUN / "cache" / "labels.parquet")[["token_id", "survive"]]
    frame = splits.merge(labels, on="token_id", validate="one_to_one").set_index("token_id").sort_index()
    assert len(frame) == len(splits) == 896
    expected = frame.loc[frame["split"].isin(["val", "test"]), "split"]
    checks, failures = {}, {}

    pred = {}
    for name in CORE:
        pred[name], failures[name] = load_scores(RUN / "outputs" / "predictions" / f"{name}.csv", expected)
    scores = pd.DataFrame(pred).dropna()
    split = expected.reindex(scores.index)
    checks["rows_per_core_file"] = {k: int(v.notna().sum()) for k, v in pred.items()}
    checks["parse_failures"] = failures

    # Validation selection, recomputed.
    v = scores.loc[split.eq("val")]
    yv = frame.loc[v.index, "survive"].to_numpy()
    val_ap = {k: ap(yv, v[k].to_numpy()) for k in (*PROMPTED, "finbert")}
    recorded = json.loads((RUN / "outputs" / "validation_choice.json").read_text())
    choice = {"best_text_model": max(val_ap, key=val_ap.get),
              "best_prompted_model": max(PROMPTED, key=val_ap.get),
              "best_qwen": max((k for k in PROMPTED if k.startswith("qwen")), key=val_ap.get)}
    checks["validation"] = {"n": len(yv), "positives": int(yv.sum()), "ap": val_ap, **choice,
                            "max_abs_ap_diff_vs_recorded": max(abs(val_ap[k] - recorded["validation_average_precision"][k])
                                                               for k in val_ap),
                            "choice_matches_recorded": all(recorded[k] == choice[k] for k in choice)}
    best, prompted = choice["best_text_model"], choice["best_prompted_model"]

    # Combined scores: mean of within-split percentile ranks.
    ranks = scores.groupby(split).rank(pct=True)
    scores["indicators_plus_tfidf"] = (ranks["indicators"] + ranks["tfidf_text"]) / 2
    scores["indicators_plus_lm"] = (ranks["indicators"] + ranks[best]) / 2

    x = scores.loc[split.eq("test")]
    t = frame.loc[x.index].reset_index()
    y = t["survive"].to_numpy()
    groups = list(t.groupby("site_group").indices.values())
    checks["test"] = {"coins": len(y), "positives": int(y.sum()),
                      "positive_sites": int(t.loc[t.survive.eq(1), "site_group"].nunique()),
                      "site_groups": len(groups)}
    arr = {k: x[k].to_numpy() for k in x}
    observed = {m: {k: fn(y, s) for k, s in arr.items()} for m, fn in METRICS.items()}
    checks["max_abs_diff_own_vs_sklearn"] = max(abs(observed[m][k] - SKLEARN[m](y, s))
                                                for m in METRICS for k, s in arr.items())

    boots = {seed: paired(y, arr, groups, seed) for seed in (SEED, ALT_SEED)}
    checks["valid_resamples"] = {str(s): len(b["roc_auc"]["indicators"]) for s, b in boots.items()}

    recorded_models = pd.read_csv(RUN / "outputs" / "model_metrics.csv").set_index("model")
    model_rows, worst = [], 0.0
    for k in arr:
        row = {"model": k}
        for m in METRICS:
            lo, hi = ci(boots[SEED][m][k])
            alo, ahi = ci(boots[ALT_SEED][m][k])
            row.update({m: observed[m][k], f"{m}_lo": lo, f"{m}_hi": hi,
                        f"{m}_lo_altseed": alo, f"{m}_hi_altseed": ahi})
            for col, val in ((m, observed[m][k]), (f"{m}_lo", lo), (f"{m}_hi", hi)):
                worst = max(worst, abs(val - recorded_models.loc[k, col]))
        model_rows.append(row)
    checks["model_metrics_max_abs_diff_vs_recorded"] = worst
    pd.DataFrame(model_rows).to_csv(OUT / "model_metrics_fresh.csv", index=False)

    trials = [("Q1 benchmark", "indicators", "indicators_plus_tfidf"), ("Q2", "qwen_zero", "fingpt_zero"),
              ("Q3", "qwen_zero", "qwen_icl"), ("Q3", "qwen_zero", "qwen_rag"),
              ("Q1", "indicators", "indicators_plus_lm"), ("Q2 fine-tuning", choice["best_qwen"], "finbert")]
    recorded_pairs = pd.read_csv(RUN / "outputs" / "results.csv")
    pair_rows, worst = [], 0.0
    for q, old, new in trials:
        for m in METRICS:
            d = observed[m][new] - observed[m][old]
            lo, hi = ci(np.subtract(boots[SEED][m][new], boots[SEED][m][old]))
            alo, ahi = ci(np.subtract(boots[ALT_SEED][m][new], boots[ALT_SEED][m][old]))
            pair_rows.append({"question": q, "reference": old, "variant": new, "metric": m, "difference": d,
                              "lo": lo, "hi": hi, "lo_altseed": alo, "hi_altseed": ahi,
                              "excludes_zero": not lo <= 0 <= hi, "excludes_zero_altseed": not alo <= 0 <= ahi})
            r = recorded_pairs.query("question == @q and reference == @old and variant == @new and metric == @m")
            assert len(r) == 1, (q, old, new, m)
            r = r.iloc[0]
            worst = max(worst, abs(d - r.difference), abs(lo - r.difference_lo), abs(hi - r.difference_hi))
    checks["paired_max_abs_diff_vs_recorded"] = worst
    pd.DataFrame(pair_rows).to_csv(OUT / "paired_fresh.csv", index=False)

    # Controls.
    ctrl_rows = []
    withheld, _ = load_scores(RUN / "name_only" / "outputs" / "predictions" / f"{best}.csv", expected)
    common = x[["indicators", best]].join(withheld.rename("name_only"), how="inner").dropna()
    tc = frame.loc[common.index].reset_index()
    rk = common.rank(pct=True)
    cs = {"identity": ((rk["indicators"] + rk["name_only"]) / 2).to_numpy(),
          "with_body": ((rk["indicators"] + rk[best]) / 2).to_numpy()}
    yc = tc["survive"].to_numpy()
    gc = list(tc.groupby("site_group").indices.values())
    masked, _ = load_scores(RUN / "masked" / "outputs" / "predictions" / f"{prompted}.csv", expected)
    sub = x[[prompted]].join(masked.dropna().rename("masked"), how="inner")
    tm = frame.loc[sub.index].reset_index()
    ms = {"unmasked": sub[prompted].to_numpy(), "masked": sub["masked"].to_numpy()}
    ym = tm["survive"].to_numpy()
    gm = list(tm.groupby("site_group").indices.values())
    recorded_body = pd.read_csv(RUN / "outputs" / "website_body_ablation.csv").set_index("metric")
    recorded_mask = pd.read_csv(RUN / "outputs" / "name_masking.csv").set_index("metric")
    worst = 0.0
    for label, yy, ss, gg, old, new, rec in (("website body withheld", yc, cs, gc, "identity", "with_body", recorded_body),
                                             ("names masked", ym, ms, gm, "unmasked", "masked", recorded_mask)):
        bs = {seed: paired(yy, ss, gg, seed) for seed in (SEED, ALT_SEED)}
        for m, fn in METRICS.items():
            d = fn(yy, ss[new]) - fn(yy, ss[old])
            lo, hi = ci(np.subtract(bs[SEED][m][new], bs[SEED][m][old]))
            alo, ahi = ci(np.subtract(bs[ALT_SEED][m][new], bs[ALT_SEED][m][old]))
            ctrl_rows.append({"control": label, "metric": m, "n_test": len(yy), "positives": int(yy.sum()),
                              "difference": d, "lo": lo, "hi": hi, "lo_altseed": alo, "hi_altseed": ahi,
                              "spans_zero": lo <= 0 <= hi, "spans_zero_altseed": alo <= 0 <= ahi,
                              "valid_resamples": len(bs[SEED][m][new])})
            worst = max(worst, abs(d - rec.loc[m, "difference"]), abs(lo - rec.loc[m, "difference_lo"]),
                        abs(hi - rec.loc[m, "difference_hi"]))
    checks["controls_max_abs_diff_vs_recorded"] = worst
    pd.DataFrame(ctrl_rows).to_csv(OUT / "controls_fresh.csv", index=False)

    tol = 1e-9
    checks["verdict"] = verdict = {
        "validation_choice_reproduced": checks["validation"]["choice_matches_recorded"],
        "all_448_test_coins_and_20_positive_sites": checks["test"]["coins"] == 448
                                                    and checks["test"]["positive_sites"] == 20,
        "2000_valid_resamples": checks["valid_resamples"][str(SEED)] == N_BOOT,
        "model_metrics_match": checks["model_metrics_max_abs_diff_vs_recorded"] < tol,
        "paired_results_match": checks["paired_max_abs_diff_vs_recorded"] < tol,
        "controls_match": checks["controls_max_abs_diff_vs_recorded"] < tol,
        "own_metrics_match_sklearn": checks["max_abs_diff_own_vs_sklearn"] < tol,
    }
    checks["verdict"] = {k: bool(v) for k, v in verdict.items()}
    (OUT / "fresh_review.json").write_text(json.dumps(checks, indent=2, default=float) + "\n")
    print(json.dumps(checks, indent=2, default=float))
    return 0 if all(checks["verdict"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
