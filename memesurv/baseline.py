"""Warning-sign baseline: logistic regression on October 2024 features."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .config import SNAPSHOT_DATE, Config
from .features import BINARY, CATEGORICAL, FEATURES, NUMERIC
from .survival import END_DATE, PREDICTION_COLUMNS, PROBABILITY_COLUMNS, cox_probabilities, cox_scores, fit_cox


def make_model(kind: str = "logreg", seed: int = 42, *, features=FEATURES) -> Pipeline:
    pre = ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]),
         [col for col in NUMERIC if col in features]),
        ("bin", "passthrough", [col for col in BINARY if col in features]),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False),
         [col for col in CATEGORICAL if col in features]),
    ])
    if kind == "logreg":
        clf = LogisticRegression(C=1.0, class_weight="balanced", max_iter=3000)
    elif kind == "gbm":
        clf = HistGradientBoostingClassifier(max_depth=4, learning_rate=0.06, max_iter=300,
                                             class_weight="balanced", random_state=seed)
    else:
        raise ValueError(kind)
    return Pipeline([("pre", pre), ("clf", clf)])


def stage1_cross_validation(cfg: Config, feats: pd.DataFrame, labels: pd.DataFrame) -> dict:
    """Stage 1: how well do warning signs alone predict survival on ALL active coins?"""
    df = feats.merge(labels[["token_id", "survive"]], on="token_id")
    y = df["survive"].values
    if y.sum() < 10 or (1 - y).sum() < 10:
        raise ValueError(f"Too few coins in one class to model ({int(y.sum())} survivors of {len(y)}).")
    cv = StratifiedKFold(5, shuffle=True, random_state=cfg.seed)
    res = {"n": len(df), "survival_rate": float(y.mean())}
    for kind in ("logreg", "gbm"):
        p = cross_val_predict(make_model(kind, cfg.seed), df[FEATURES], y, cv=cv, method="predict_proba")[:, 1]
        res[f"{kind}_auroc"] = float(roc_auc_score(y, p))
        res[f"{kind}_avg_precision"] = float(average_precision_score(y, p))
    # Coefficients from a fit on everything, for the "which warning signs matter" slide
    model = make_model("logreg", cfg.seed).fit(df[FEATURES], y)
    names = model.named_steps["pre"].get_feature_names_out()
    coef = pd.DataFrame({"feature": [n.split("__", 1)[1] for n in names],
                         "coefficient": model.named_steps["clf"].coef_[0]})
    coef["odds_ratio"] = np.exp(coef["coefficient"])
    coef = coef.reindex(coef["coefficient"].abs().sort_values(ascending=False).index)
    coef.to_csv(cfg.out_dir / "stage1_coefficients.csv", index=False)
    pd.Series(res).to_csv(cfg.out_dir / "stage1_summary.csv", header=["value"])
    print(f"Stage 1 on {res['n']:,} active coins (survival rate {res['survival_rate']:.1%}), 5-fold CV:")
    for kind, label in (("logreg", "logistic regression"), ("gbm", "gradient boosting")):
        print(f"  {label:<20} AUROC {res[f'{kind}_auroc']:.3f}   avg precision {res[f'{kind}_avg_precision']:.3f}")
    return res


def predict_heldout(cfg: Config, feats: pd.DataFrame, labels: pd.DataFrame, splits: pd.DataFrame) -> None:
    """Stage 2 baseline: train on every active coin outside val/test, score val and test.

    Writes predictions/warning_signs.csv (+ the gradient-boosting variant).
    """
    df = feats.merge(labels[["token_id", "survive"]], on="token_id")
    df = df.merge(splits[["token_id", "split"]], on="token_id", how="left")
    held = df["split"].isin(["val", "test"])
    train, heldout = df[~held], df[held]
    for kind, name in (("logreg", "warning_signs"), ("gbm", "warning_signs_gbm")):
        model = make_model(kind, cfg.seed).fit(train[FEATURES], train["survive"].values)
        out = heldout[["token_id", "split"]].copy()
        out["score"] = model.predict_proba(heldout[FEATURES])[:, 1]
        out.to_csv(cfg.preds_dir / f"{name}.csv", index=False)
    print(f"Baseline trained on {len(train):,} coins; scored {len(heldout):,} validation and test coins.")


def predict_cox_heldout(cfg: Config, feats: pd.DataFrame, labels: pd.DataFrame, splits: pd.DataFrame) -> None:
    """Stage 2 Cox baseline: fit preprocessing and the model on train coins only."""
    labels = labels.loc[labels["date_known"], ["token_id", "time_days", "event"]]
    frame = splits.merge(labels, on="token_id", validate="one_to_one")
    frame = frame.merge(feats, on="token_id", validate="one_to_one")
    if len(frame) != len(splits):
        raise ValueError("All split coins must have observed times and October 2024 features.")
    pre = make_model().named_steps["pre"]
    pre.set_params(cat__drop="first")
    train = frame.loc[frame["split"].eq("train")].reset_index(drop=True)
    held = frame.loc[frame["split"].isin(["val", "test"])].reset_index(drop=True)
    train_x = pd.DataFrame(pre.fit_transform(train[FEATURES]), columns=pre.get_feature_names_out())
    keep = train_x.columns[train_x.nunique() > 1].tolist()
    model = fit_cox(train_x.join(train[["time_days", "event"]]), keep)
    held_x = pd.DataFrame(pre.transform(held[FEATURES]), columns=train_x.columns)[keep]
    out = held[["token_id", "split"]].copy()
    horizon = (pd.Timestamp(END_DATE) - pd.Timestamp(SNAPSHOT_DATE)).days
    out[list(PROBABILITY_COLUMNS)] = cox_probabilities(model, held_x, horizon)
    out["score"] = cox_scores(model, held_x)
    out["model"], out["setting"], out["parse_ok"] = "cox", "indicators", True
    out.loc[:, list(PREDICTION_COLUMNS)].to_csv(cfg.preds_dir / "cox.csv", index=False)
