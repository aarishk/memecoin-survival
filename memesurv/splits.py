"""Train / validation / test split for coins with a readable website.

Coins that share a website (the same project on several chains, or copied
sites) are kept in the same split, so a model can never see a test site in
training or retrieve it as a RAG neighbour.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config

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


def _take_groups(groups: pd.DataFrame, size: int, rng: np.random.Generator) -> set:
    """Pick whole groups, stratified on whether the group holds a survivor, up to ~size coins."""
    total = groups["n"].sum()
    chosen = set()
    for _, stratum in groups.groupby("any_survivor"):
        target = size * stratum["n"].sum() / total
        order = rng.permutation(len(stratum))
        got = 0
        for i in order:
            if got >= target:
                break
            row = stratum.iloc[i]
            if row["n"] > max(10, 0.02 * size):       # skip unusually large groups for held-out sets
                continue
            chosen.add(row.name)
            got += row["n"]
    return chosen


def make_splits(cfg: Config, text: pd.DataFrame, labels: pd.DataFrame, master: pd.DataFrame,
                force: bool = False) -> pd.DataFrame:
    """Create the split once and keep it: later label updates must not move coins between
    splits, or cached model scores would no longer line up. Use force=True to redo it."""
    if cfg.cache("splits.csv").exists() and not force:
        out = load_splits(cfg).merge(labels[["token_id", "survive"]], on="token_id")
        print("Using the existing split (pass force=True to redraw it). With current labels:")
        _summary(out)
        return out
    df = text[text["readable"]].merge(labels[["token_id", "survive"]], on="token_id")
    df = df.merge(master[["token_id", "domain"]], on="token_id", how="left")
    df["site_group"] = [site_group(d, h) for d, h in zip(df["domain"].fillna(""), df["text_hash"])]
    df["site_group"] = _merge_groups(df)

    n = len(df)
    test_size, val_size = cfg.test_size, cfg.val_size
    if test_size < 1:                                 # a fraction: survivors are rare, so test on a large share
        test_size = int(round(test_size * n))
    elif n < 2.5 * (test_size + val_size):            # small sample: shrink the held-out sets
        test_size, val_size = int(0.25 * n), int(0.15 * n)
        print(f"Only {n:,} readable coins: using test={test_size}, validation={val_size}.")

    rng = np.random.default_rng(cfg.seed)
    groups = df.groupby("site_group").agg(n=("token_id", "size"), any_survivor=("survive", "max"))
    test_groups = _take_groups(groups, test_size, rng)
    val_groups = _take_groups(groups.drop(index=list(test_groups)), val_size, rng)
    df["split"] = np.where(df["site_group"].isin(test_groups), "test",
                           np.where(df["site_group"].isin(val_groups), "val", "train"))
    out = df[["token_id", "split", "site_group", "survive"]]
    out[["token_id", "split", "site_group"]].to_csv(cfg.cache("splits.csv"), index=False)
    _summary(out)
    return out


def _summary(out: pd.DataFrame) -> None:
    summary = out.groupby("split")["survive"].agg(coins="size", survivors="sum", rate="mean")
    print(summary.reindex(["train", "val", "test"]).to_string(float_format=lambda v: f"{v:.3f}"))
    n_pos = int(summary.loc["test", "survivors"]) if "test" in summary.index else 0
    n_neg = int(summary.loc["test", "coins"]) - n_pos if "test" in summary.index else 0
    if min(n_pos, n_neg) < 40:
        print(f"WARNING: the test set has only {min(n_pos, n_neg)} coins in its smaller class, so confidence "
              "intervals will be wide. Consider a larger cfg.test_size and split(cfg, force=True) "
              "BEFORE running the text models.")


def load_splits(cfg: Config) -> pd.DataFrame:
    return pd.read_csv(cfg.cache("splits.csv"))


def text_frame(cfg: Config, master: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """Readable coins with split, current label, name and website text: the input to every text model."""
    text = pd.read_parquet(cfg.cache("website_text.parquet"))
    df = load_splits(cfg).merge(labels[["token_id", "survive"]], on="token_id")
    df = df.merge(text[["token_id", "text"]], on="token_id")
    return df.merge(master[["token_id", "name", "symbol", "chain"]], on="token_id")
