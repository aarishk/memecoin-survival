"""Download MemeChain and merge its CSVs into one table keyed on (address, platform).

File and column names follow the dataset's Zenodo README (where the real headers differ,
COLUMN_ALIASES below maps them):
  confirmed_meme_coins.csv        symbol, name, platform, address
  final_filtered_meme_coins.csv   address, platform, smart_contract_creation_date (shipped as creation_date)
  economic_info_data.csv          price, market_cap, volume, creation_date   (active coins)
  social_info.csv                 website, twitter, telegram, discord
  web_page_analysis.csv           url, registrar, expiration_date, chain_patrol_status, domain_name
  html_web_pages_path.csv         address, platform, html_path
  memes_with_image_paths.csv      address, platform, path
  html_web_pages.zip              {blockchain}/{token_name}_{address}.html
"""
from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import pandas as pd

from .config import CHAIN_ALIASES, EVM_CHAINS, SNAPSHOT_DATE, ZENODO_MD5, ZENODO_URL, Config

KEY = ["address", "platform"]

# The CSV headers do not always match the README (final_filtered_meme_coins.csv ships
# "creation_date", not "smart_contract_creation_date"). Per file: name used here -> other accepted names.
COLUMN_ALIASES = {
    "final_filtered_meme_coins.csv": {"smart_contract_creation_date": ["creation_date", "contract_creation_date", "created_at"]},
    "economic_info_data.csv": {"price": ["current_price", "price_usd"],
                               "market_cap": ["marketcap", "market_cap_usd"],
                               "volume": ["total_volume", "volume_24h", "volume_usd"]},
    "html_web_pages_path.csv": {"html_path": ["path", "file_path"]},
}


def _apply_aliases(df, name):
    for canon, alts in COLUMN_ALIASES.get(name, {}).items():
        alt = next((a for a in alts if a in df.columns), None)
        if canon not in df.columns and alt:
            df = df.rename(columns={alt: canon})
    return df


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------
def download_memechain(cfg: Config, url: str = ZENODO_URL, md5: str | None = ZENODO_MD5) -> Path:
    """Download data.zip (about 710 MB) into cfg.raw_dir and unzip it. Safe to re-run."""
    import requests

    zpath = cfg.raw_dir / "data.zip"
    if find_file(cfg, "confirmed_meme_coins.csv", required=False) is not None:
        print("MemeChain already unzipped in", cfg.raw_dir)
        return cfg.raw_dir
    if not zpath.exists() or (md5 and _md5(zpath) != md5):
        print("Downloading MemeChain from Zenodo (about 710 MB)...")
        tmp = zpath.with_suffix(".part")
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            done = 0
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    f.write(chunk)
                    done += len(chunk)
                    if done % (50 << 20) < (1 << 20):
                        print(f"  {done / 1e6:,.0f} MB")
        tmp.rename(zpath)
        if md5 and _md5(zpath) != md5:
            raise IOError("data.zip checksum does not match Zenodo; delete it and download again.")
    print("Unzipping...")
    with zipfile.ZipFile(zpath) as z:
        z.extractall(cfg.raw_dir)
    return cfg.raw_dir


def _md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_file(cfg: Config, name: str, required: bool = True) -> Path | None:
    """Locate a dataset file anywhere under cfg.raw_dir."""
    hits = sorted(cfg.raw_dir.rglob(name), key=lambda p: len(p.parts))
    if hits:
        return hits[0]
    if required:
        raise FileNotFoundError(
            f"{name} not found under {cfg.raw_dir}. Run download_memechain(cfg) first, "
            "or unzip data.zip from https://zenodo.org/records/18246856 into that folder.")
    return None


# ---------------------------------------------------------------------------
# Loading helpers
# ---------------------------------------------------------------------------
def _read(cfg: Config, name: str, required: bool = True) -> pd.DataFrame | None:
    path = find_file(cfg, name, required=required)
    if path is None:
        return None
    df = pd.read_csv(path, dtype=str, keep_default_na=True, low_memory=False)
    df.columns = [c.strip().lower() for c in df.columns]
    df = df.loc[:, [c for c in df.columns if not c.startswith("unnamed")]]
    df = _apply_aliases(df, name)
    for c in KEY:
        if c in df.columns:
            df[c] = df[c].astype(str).str.strip()
    return df


def _need(df: pd.DataFrame, cols: list[str], fname: str) -> None:
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise KeyError(f"{fname}: expected column(s) {missing}, found {list(df.columns)}. "
                       "Update the loader in memesurv/data.py to match.")


def to_chain(platform: pd.Series) -> pd.Series:
    """Map MemeChain platform names to DexScreener chain ids."""
    norm = platform.astype(str).str.strip().str.lower()
    # The four study chains get DexScreener ids; any other platform keeps its own name
    # and is left out of the study population (see build_master).
    return norm.map(CHAIN_ALIASES).fillna(norm)


def match_address(chain: pd.Series, address: pd.Series) -> pd.Series:
    """Address form used for matching API responses: lower-case on EVM chains only."""
    return address.where(~chain.isin(EVM_CHAINS), address.str.lower())


def domain_of(url) -> str:
    if not isinstance(url, str) or not url.strip():
        return ""
    u = url.strip()
    if "://" not in u:
        u = "http://" + u
    try:
        host = urlparse(u).netloc.lower().split(":")[0]
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def _present(s: pd.Series) -> pd.Series:
    t = s.astype(str).str.strip().str.lower()
    return s.notna() & ~t.isin(["", "nan", "none", "null", "[]", "n/a"])


# ---------------------------------------------------------------------------
# Master table
# ---------------------------------------------------------------------------
def build_master(cfg: Config, verbose: bool = True) -> pd.DataFrame:
    """One row per coin, with everything known about it in October 2024."""
    reg = _read(cfg, "confirmed_meme_coins.csv")
    _need(reg, KEY + ["name", "symbol"], "confirmed_meme_coins.csv")
    m = reg.drop_duplicates(KEY)[KEY + ["name", "symbol"]].copy()

    dated = _read(cfg, "final_filtered_meme_coins.csv")
    _need(dated, KEY + ["smart_contract_creation_date"], "final_filtered_meme_coins.csv")
    m = m.merge(dated.drop_duplicates(KEY)[KEY + ["smart_contract_creation_date"]], on=KEY, how="left")

    econ = _read(cfg, "economic_info_data.csv")
    _need(econ, KEY + ["price", "market_cap", "volume"], "economic_info_data.csv")
    econ = econ.drop_duplicates(KEY).rename(columns={"creation_date": "econ_creation_date"})
    econ["active_2024"] = True
    keep = KEY + ["price", "market_cap", "volume", "active_2024"] + (
        ["econ_creation_date"] if "econ_creation_date" in econ.columns else [])
    m = m.merge(econ[keep], on=KEY, how="left")
    m["active_2024"] = m["active_2024"].eq(True)

    social = _read(cfg, "social_info.csv")
    _need(social, KEY, "social_info.csv")
    social = social.drop_duplicates(KEY)
    for c in ["website", "twitter", "telegram", "discord"]:
        if c not in social.columns:
            social[c] = np.nan
    m = m.merge(social[KEY + ["website", "twitter", "telegram", "discord"]], on=KEY, how="left")

    web = _read(cfg, "web_page_analysis.csv", required=False)
    web_cols = ["registrar", "expiration_date", "chain_patrol_status", "domain_name"]
    if web is not None:
        for c in web_cols:
            if c not in web.columns:
                web[c] = np.nan
        if all(k in web.columns for k in KEY):
            m = m.merge(web.drop_duplicates(KEY)[KEY + web_cols], on=KEY, how="left")
        elif "url" in web.columns:  # fall back to joining on the website URL
            web["_dom"] = web["url"].map(domain_of)
            web = web[web["_dom"] != ""].drop_duplicates("_dom")
            m["_dom"] = m["website"].map(domain_of)
            m = m.merge(web[["_dom"] + web_cols], on="_dom", how="left").drop(columns="_dom")
    for c in web_cols:
        if c not in m.columns:
            m[c] = np.nan

    html = _read(cfg, "html_web_pages_path.csv", required=False)
    if html is not None and "html_path" in html.columns:
        m = m.merge(html.drop_duplicates(KEY)[KEY + ["html_path"]], on=KEY, how="left")
    else:
        m["html_path"] = np.nan

    img = _read(cfg, "memes_with_image_paths.csv", required=False)
    if img is not None:
        pcol = "path" if "path" in img.columns else next((c for c in img.columns if "path" in c), None)
        if pcol:
            img = img.drop_duplicates(KEY).rename(columns={pcol: "logo_path"})
            m = m.merge(img[KEY + ["logo_path"]], on=KEY, how="left")
    if "logo_path" not in m.columns:
        m["logo_path"] = np.nan

    # ---- tidy types -------------------------------------------------------
    m["chain"] = to_chain(m["platform"])
    m["active_2024_any_chain"] = m["active_2024"]
    m["active_2024"] = m["active_2024"] & m["chain"].isin(set(CHAIN_ALIASES.values()))   # study population
    m["token_id"] = m["chain"] + ":" + m["address"]
    m["match_address"] = match_address(m["chain"], m["address"])
    for c in ["price", "market_cap", "volume"]:
        m[c] = pd.to_numeric(m[c], errors="coerce")
    m["created"] = _to_naive_utc(m["smart_contract_creation_date"])
    if "econ_creation_date" in m.columns:
        m["created"] = m["created"].fillna(_to_naive_utc(m["econ_creation_date"]))
    m["domain_expiry"] = _to_naive_utc(m["expiration_date"])
    snap = pd.Timestamp(SNAPSHOT_DATE)
    m["age_days"] = (snap - m["created"]).dt.total_seconds() / 86400.0
    m.loc[m["age_days"] < -31, "age_days"] = np.nan   # creation after the snapshot: treat as unknown
    m["age_days"] = m["age_days"].clip(lower=0)
    m["domain"] = m["website"].map(domain_of)
    dn = m["domain_name"].astype(str).str.strip().str.lower()
    m["domain"] = m["domain"].where(m["domain"] != "", dn.where(_present(m["domain_name"]), ""))
    m["has_website"] = _present(m["website"])
    m["has_html"] = _present(m["html_path"])
    m["has_logo"] = _present(m["logo_path"])
    for c in ["twitter", "telegram", "discord"]:
        m[f"has_{c}"] = _present(m[c])
    m = m.drop_duplicates("token_id").reset_index(drop=True)

    if verbose:
        print(schema_report(m))
    m.to_parquet(cfg.cache("master.parquet"), index=False)
    return m


def _to_naive_utc(s: pd.Series) -> pd.Series:
    """Parse dates or unix timestamps to timezone-naive UTC datetimes."""
    num = pd.to_numeric(s, errors="coerce")
    if s.notna().any() and num.notna().sum() >= 0.8 * s.notna().sum():   # unix seconds (or milliseconds)
        unit = "ms" if num.dropna().median() > 1e11 else "s"
        return pd.to_datetime(num, unit=unit, errors="coerce")
    d = pd.to_datetime(s, errors="coerce", utc=True, format="mixed")
    return d.dt.tz_localize(None)


def load_master(cfg: Config) -> pd.DataFrame:
    p = cfg.cache("master.parquet")
    return pd.read_parquet(p) if p.exists() else build_master(cfg)


def schema_report(m: pd.DataFrame) -> str:
    """Counts to compare against the numbers in the MemeChain paper."""
    act = m[m["active_2024"]]
    lines = [
        "MemeChain summary (paper values in brackets)",
        f"  coins in registry            {len(m):>7,}   [34,988]",
        f"  with verified launch date    {m['smart_contract_creation_date'].notna().sum():>7,}   [31,811]",
        f"  active in Oct 2024, any chain {int(m['active_2024_any_chain'].sum()):>6,}   [20,692]",
        f"  ...on the 4 study chains     {len(act):>7,}   (this is the study population)",
        f"  with a saved HTML page       {m['has_html'].sum():>7,}   [6,766 working sites]",
        f"  with a logo                  {m['has_logo'].sum():>7,}   [about 15,000]",
        "  active coins per study chain: " + ", ".join(f"{k} {v:,}" for k, v in act["chain"].value_counts().items()),
        f"  active coins on other chains (excluded): {int((m['active_2024_any_chain'] & ~m['active_2024']).sum()):,}",
        f"  active coins with a saved HTML page: {int(act['has_html'].sum()):,}",
        f"  active coins with unknown age: {int(act['age_days'].isna().sum()):,}",
    ]
    return "\n".join(lines)
