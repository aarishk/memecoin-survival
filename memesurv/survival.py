"""Shared survival schema and statistical helpers (PLAN §§3–4, 6)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from lifelines import CoxPHFitter, KaplanMeierFitter
from lifelines.statistics import multivariate_logrank_test
from lifelines.utils import concordance_index

END_DATE = "2026-11-15"
CUTOFFS = (91, 365)
CATEGORIES = ("A", "B", "C", "D")
SURVIVAL_COLUMNS = (
    "token_id", "chain", "entry_date", "end_date", "last_active_date", "event",
    "time_days", "date_known", "date_source", "category", "alive_snapshots",
)
PROBABILITY_COLUMNS = tuple(f"p_{category}" for category in CATEGORIES)
PREDICTION_COLUMNS = ("token_id", "split", *PROBABILITY_COLUMNS, "score", "model", "setting", "parse_ok")


def load_survival(path) -> pd.DataFrame:
    """Load the shared CSV; do not treat provisional binary labels as survival times."""
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing; use the synthetic demo or wait for labels-v1.")
    df = pd.read_csv(path, dtype={"token_id": str, "category": str})
    if set(df) != set(SURVIVAL_COLUMNS) or df["token_id"].isna().any() or df["token_id"].duplicated().any():
        raise ValueError(f"{path} must have the PLAN §4 columns and one row per coin.")
    if not df["event"].isin([0, 1]).all() or not df["category"].dropna().isin(CATEGORIES).all():
        raise ValueError(f"Invalid event or category in {path}.")
    if not all(pd.api.types.is_bool_dtype(df[c]) for c in ("date_known", "alive_snapshots")):
        raise ValueError(f"Invalid date_known or alive_snapshots in {path}.")
    return df.loc[:, list(SURVIVAL_COLUMNS)]


def c_index(time_days, scores, event) -> float:
    """Harrell's C-index. Larger scores predict longer survival; undefined returns NaN."""
    try:
        return float(concordance_index(time_days, scores, event_observed=event))
    except ZeroDivisionError:
        return float("nan")


def paired_bootstrap(time_days, scores: dict[str, np.ndarray], event, n_boot: int = 2000,
                     seed: int = 42) -> dict[str, np.ndarray]:
    """Resample the same rows for every model; resamples with no comparable pairs are skipped."""
    t, e = np.asarray(time_days), np.asarray(event)
    s = {key: np.asarray(values) for key, values in scores.items()}
    if len(t) != len(e) or not s or any(len(values) != len(t) for values in s.values()) or n_boot < 1:
        raise ValueError("Bootstrap requires matching inputs, at least one model and a positive n_boot.")
    if any(not np.isfinite(values).all() for values in s.values()):
        raise ValueError("Bootstrap scores must be finite on the shared rows.")
    if not np.isfinite(c_index(t, next(iter(s.values())), e)):
        return {key: np.array([]) for key in s}
    rng = np.random.default_rng(seed)
    out = {key: [] for key in s}
    for _ in range(n_boot * 20):  # bound retries even for sparse comparable pairs
        idx = rng.integers(0, len(t), len(t))
        sample = {key: c_index(t[idx], values[idx], e[idx]) for key, values in s.items()}
        if all(np.isfinite(value) for value in sample.values()):
            for key, value in sample.items():
                out[key].append(value)
            if len(next(iter(out.values()))) == n_boot:
                break
    return {key: np.asarray(values) for key, values in out.items()}


def kaplan_meier(df: pd.DataFrame, group: str) -> dict[str, KaplanMeierFitter]:
    """Fit ordinary KM to exact events and right-censored observations, not unknown dates."""
    known = df.dropna(subset=["time_days"])
    return {
        str(name): KaplanMeierFitter().fit(rows["time_days"], rows["event"], label=str(name))
        for name, rows in known.groupby(group, observed=True)
    }


def logrank(df: pd.DataFrame, group: str):
    """Return lifelines' omnibus log-rank test on the groups with observed times."""
    known = df.dropna(subset=["time_days", group])
    if known[group].nunique() < 2:
        raise ValueError("The log-rank test requires at least two groups with observed times.")
    return multivariate_logrank_test(known["time_days"], known[group], known["event"])


def fit_cox(df: pd.DataFrame, covariates, penalizer: float = 0.01) -> CoxPHFitter:
    """Fit Cox PH on prepared numerical covariates and rows with observed times."""
    known = df.loc[:, ["time_days", "event", *covariates]].dropna(subset=["time_days"])
    return CoxPHFitter(penalizer=penalizer).fit(known, duration_col="time_days", event_col="event")


def cox_scores(model: CoxPHFitter, covariates: pd.DataFrame) -> np.ndarray:
    """Return minus partial hazard so higher scores predict longer survival."""
    return -model.predict_partial_hazard(covariates).to_numpy()


def cox_probabilities(model: CoxPHFitter, covariates: pd.DataFrame, end_days: int) -> np.ndarray:
    """Partition the predicted survival curve at 91 days, 365 days and end of follow-up."""
    if end_days <= CUTOFFS[-1]:
        raise ValueError("End of follow-up must be after both category cutoffs.")
    s = model.predict_survival_function(covariates, times=[*CUTOFFS, end_days]).to_numpy().T
    return np.column_stack((1 - s[:, 0], s[:, 0] - s[:, 1], s[:, 1] - s[:, 2], s[:, 2]))
