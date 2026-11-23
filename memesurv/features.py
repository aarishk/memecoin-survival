"""Warning-sign features: everything here was knowable in October 2024."""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from .config import SNAPSHOT_DATE

NUMERIC = ["age_days", "log_market_cap", "log_volume", "turnover", "days_to_domain_expiry", "n_socials"]
BINARY = ["has_logo", "has_website", "has_html", "has_twitter", "has_telegram", "has_discord",
          "age_missing", "expiry_missing"]
CATEGORICAL = ["chain", "registrar_group", "name_theme"]
FEATURES = NUMERIC + BINARY + CATEGORICAL

THEMES = [
    ("dog", r"dog|doge|shib|inu|floki|pup|wif|bonk|corgi|akita"),
    ("cat", r"cat|kitty|kitten|meow|popcat|neko|mew"),
    ("frog", r"pepe|frog|kek|toad|brett"),
    ("politics", r"trump|biden|maga|kamala|harris|elon|musk|putin|obama"),
    ("ai", r"\bai\b|gpt|agent|neural|bot\b|grok"),
    ("moon", r"moon|rocket|mars|safe|baby|100x|pump|gem"),
]


def name_theme(name, symbol) -> str:
    text = f"{name or ''} {symbol or ''}".lower()
    for theme, pat in THEMES:
        if re.search(pat, text):
            return theme
    return "other"


def build_features(master: pd.DataFrame, top_registrars: int = 8) -> pd.DataFrame:
    """Feature table for the coins that were active in October 2024."""
    m = master[master["active_2024"]].copy()
    f = pd.DataFrame({"token_id": m["token_id"].values})
    f["chain"] = m["chain"].values
    f["age_days"] = m["age_days"].values
    f["age_missing"] = m["age_days"].isna().values.astype(int)
    mc = m["market_cap"].clip(lower=0).fillna(0).values
    vol = m["volume"].clip(lower=0).fillna(0).values
    f["log_market_cap"] = np.log1p(mc)
    f["log_volume"] = np.log1p(vol)
    f["turnover"] = np.clip(vol / np.maximum(mc, 1.0), 0, 10)       # 24h volume / market cap
    snap = pd.Timestamp(SNAPSHOT_DATE)
    days = (pd.to_datetime(m["domain_expiry"]) - snap).dt.total_seconds().values / 86400.0
    f["days_to_domain_expiry"] = np.clip(days, -365, 3650)
    f["expiry_missing"] = np.isnan(days).astype(int)
    for c in ["has_logo", "has_website", "has_html", "has_twitter", "has_telegram", "has_discord"]:
        f[c] = m[c].values.astype(int)
    f["n_socials"] = f[["has_twitter", "has_telegram", "has_discord"]].sum(axis=1)
    reg = m["registrar"].astype(str).str.strip().str.lower().replace({"nan": "none", "": "none", "none": "none"})
    reg = reg.str.replace(r"[^a-z0-9 ]", "", regex=True).str.split().str[0].fillna("none")
    top = [r for r in reg.value_counts().index if r != "none"][:top_registrars]
    f["registrar_group"] = np.where(reg.isin(top), reg, np.where(reg == "none", "none", "other"))
    f["name_theme"] = [name_theme(n, s) for n, s in zip(m["name"], m["symbol"])]
    return f.reset_index(drop=True)
