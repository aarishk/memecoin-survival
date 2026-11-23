"""Train / validation / test split for coins with a readable website.

Coins that share a website (the same project on several chains, or copied
sites) are kept in the same split, so a model can never see a test site in
training or retrieve it as a RAG neighbour.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from .config import Config
from .survival import CATEGORIES

SPLIT_COLUMNS = ("token_id", "site_group", "split")

GENERIC_HOSTS = ("linktr.ee", "t.me", "twitter.com", "x.com", "github.io", "vercel.app", "netlify.app",
                 "carrd.co", "wixsite.com", "medium.com", "pump.fun", "dexscreener.com", "four.meme",
                 "webflow.io", "pages.dev", "framer.website", "framer.app", "notion.site", "gitbook.io")


def site_group(domain: str, text_hash: str) -> str:
    """Group id: the site's domain, unless it is a shared host or missing."""
    d = (domain or "").lower()
    if not d or any(d == h or d.endswith("." + h) for h in GENERIC_HOSTS):
        return "hash:" + text_hash
    return "dom:" + d


def _merge_groups(df: pd.DataFrame) -> pd.Series:
    """Union coins that share a domain group OR identical text."""
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for g, h in zip(df["site_group"], "hash:" + df["text_hash"]):
        parent[find(g)] = find(h)
    return df["site_group"].map(find)


def _take_groups(counts: pd.DataFrame, size: int, rng: np.random.Generator, exact: bool) -> set:
    """Choose whole site groups while minimizing deviation from the target A–D mix."""
    if not 0 < size < counts.to_numpy().sum():
        raise ValueError(f"Cannot hold out {size} coins and retain a nonempty remainder.")
    # Groups with the same category histogram are interchangeable for the objective.
    pools = counts.groupby(list(counts.columns), sort=True).groups
    profiles = np.asarray(list(pools), dtype=float).reshape(-1, counts.shape[1]).T
    m, k = profiles.shape
    group_sizes = profiles.sum(axis=0)
    target = counts.sum().to_numpy() * size / counts.to_numpy().sum()
    balance = np.column_stack([profiles, np.eye(m), -np.eye(m), np.zeros((m, 2))])
    total = np.r_[group_sizes, np.zeros(2 * m), 1., -1.]
    upper = [len(pool) for pool in pools.values()] + [np.inf] * (2 * m) + [0 if exact else np.inf] * 2
    weights = 1 / np.maximum(target, 1)
    objective = np.r_[np.zeros(k), weights, weights, 2., 2.]
    constraints = [LinearConstraint(np.vstack([balance, total]), np.r_[target, size], np.r_[target, size]),
                   LinearConstraint(np.r_[group_sizes, np.zeros(2 * m + 2)], 1, counts.to_numpy().sum() - 1)]
    result = milp(objective, integrality=np.r_[np.ones(k), np.zeros(2 * m + 2)],
                  bounds=Bounds(0, upper), constraints=constraints)
    if not result.success:
        raise ValueError(f"Cannot allocate the requested website-grouped split ({size} coins): {result.message}")
    return {group for pool, n in zip(pools.values(), np.rint(result.x[:k]).astype(int))
            for group in rng.permutation(pool.to_numpy())[:n]}


def make_splits(cfg: Config, text: pd.DataFrame, labels: pd.DataFrame, master: pd.DataFrame,
                force: bool = False) -> pd.DataFrame:
    """Create the split once and keep it: later label updates must not move coins between
    splits, or cached model scores would no longer line up. Use force=True to redo it."""
    eligible = labels.loc[labels["date_known"] & labels["category"].isin(CATEGORIES), ["token_id", "category"]]
    df = text[text["readable"]].merge(master[["token_id", "domain"]], on="token_id",
                                    how="left", validate="one_to_one")
    df["site_group"] = [site_group(d, h) for d, h in zip(df["domain"].fillna(""), df["text_hash"])]
    df["site_group"] = _merge_groups(df)
    df = df.merge(eligible, on="token_id", validate="one_to_one")

    n = len(df)
    test_size, val_size = cfg.test_size, cfg.val_size
    if test_size < 1:
        test_size = int(round(test_size * n))
    elif cfg.demo and n < 2.5 * (test_size + val_size):
        test_size, val_size = int(0.25 * n), int(0.15 * n)
    if not 0 < val_size < n or not 0 < test_size < n - val_size:
        raise ValueError("Not enough eligible website coins for the requested train/val/test split.")
    if cfg.cache("splits.csv").exists() and not force:
        saved = load_splits(cfg)
        wanted = df.set_index("token_id")["site_group"].sort_index()
        if (not saved.set_index("token_id")["site_group"].sort_index().equals(wanted)
                or (saved["split"] == "val").sum() != val_size):
            raise ValueError("Existing splits.csv does not match survival-label eligibility or site groups. "
                             "Use a fresh data root or back up the file and explicitly regenerate it.")
        out = saved.merge(eligible, on="token_id", validate="one_to_one")
        _summary(out)
        return out

    rng = np.random.default_rng(cfg.seed)
    groups = pd.crosstab(df["site_group"], df["category"]).reindex(columns=CATEGORIES, fill_value=0)
    val_groups = _take_groups(groups, val_size, rng, exact=True)
    test_groups = _take_groups(groups.drop(index=list(val_groups)), test_size, rng, exact=False)
    df["split"] = np.where(df["site_group"].isin(test_groups), "test",
                           np.where(df["site_group"].isin(val_groups), "val", "train"))
    out = df[[*SPLIT_COLUMNS, "category"]]
    out[list(SPLIT_COLUMNS)].to_csv(cfg.cache("splits.csv"), index=False)
    _summary(out)
    return out


def _summary(out: pd.DataFrame) -> None:
    summary = pd.crosstab(out["split"], out["category"]).reindex(
        index=["train", "val", "test"], columns=CATEGORIES, fill_value=0)
    print(summary.assign(total=summary.sum(axis=1)).to_string())


def load_splits(cfg: Config) -> pd.DataFrame:
    df = pd.read_csv(cfg.cache("splits.csv"))
    if (set(df) != set(SPLIT_COLUMNS) or df.isna().any().any() or df["token_id"].duplicated().any()
            or not df["split"].isin(["train", "val", "test"]).all()
            or df.groupby("site_group")["split"].nunique().gt(1).any()):
        raise ValueError("Invalid splits.csv: check columns, unique coins and disjoint site groups.")
    return df.loc[:, list(SPLIT_COLUMNS)]


def text_frame(cfg: Config, master: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """Readable coins with split, current label, name and website text: the input to every text model."""
    text = pd.read_parquet(cfg.cache("website_text.parquet"))
    eligible = labels.loc[labels["date_known"], ["token_id", "category", "time_days", "event", "alive_snapshots"]]
    df = load_splits(cfg).merge(eligible, on="token_id", validate="one_to_one")
    df["survive"] = df["alive_snapshots"].astype(int)  # temporary compatibility with binary runners
    df = df.merge(text[["token_id", "text"]], on="token_id")
    return df.merge(master[["token_id", "name", "symbol", "chain"]], on="token_id")
