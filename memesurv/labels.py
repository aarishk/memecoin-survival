"""Build the November 2026 survival label from DexScreener's free public API.

Endpoints used (no key needed, about 300 requests a minute):
  GET /tokens/v1/{chainId}/{addr1,addr2,...}   up to 30 token addresses per call
  GET /token-pairs/v1/{chainId}/{address}      all pools of one token

A coin is ALIVE in a snapshot if at least one of its pools has both
  24-hour volume >= vol_threshold  and  liquidity >= liq_threshold.
A coin SURVIVES if it is alive in every snapshot taken (we take two, days apart).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .config import EVM_CHAINS, Config

API = "https://api.dexscreener.com"
BATCH = 30          # addresses per call
PAIR_CAP = 30       # a batch response holding this many pairs may be truncated
EXPLORERS = {
    "ethereum": "https://etherscan.io/token/{a}",
    "bsc": "https://bscscan.com/token/{a}",
    "base": "https://basescan.org/token/{a}",
    "solana": "https://solscan.io/token/{a}",
}


class DexScreenerClient:
    """Small polite client: rate limit, retries with backoff, clear errors."""

    def __init__(self, session=None, requests_per_minute: int = 240, max_retries: int = 6):
        if session is None:
            import requests
            session = requests.Session()
            session.headers.update({"Accept": "application/json", "User-Agent": "memesurv-course-project"})
        self.session = session
        self.min_gap = 60.0 / requests_per_minute
        self.max_retries = max_retries
        self._last = 0.0
        self.n_calls = 0

    def get(self, path: str) -> list[dict]:
        url = API + path
        for attempt in range(self.max_retries):
            wait = self.min_gap - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                r = self.session.get(url, timeout=30)
            except Exception as e:  # network hiccup: back off and retry
                if attempt == self.max_retries - 1:
                    raise
                time.sleep(min(60, 2 ** attempt))
                continue
            self.n_calls += 1
            if r.status_code == 200:
                body = r.json()
                if isinstance(body, dict):           # older response shape
                    body = body.get("pairs") or []
                return body or []
            if r.status_code == 404:
                return []
            if r.status_code == 429 or r.status_code >= 500:
                retry_after = float(r.headers.get("Retry-After", 0) or 0)
                time.sleep(max(retry_after, min(120, 3 * 2 ** attempt)))
                continue
            raise RuntimeError(f"DexScreener returned HTTP {r.status_code} for {url}")
        raise RuntimeError(f"DexScreener kept failing for {url}")


def default_client(cfg: Config, tag: str) -> DexScreenerClient:
    if cfg.demo:                                    # offline mock with the same response shape
        from .demo import MockDexScreener
        return DexScreenerClient(session=MockDexScreener(cfg, tag), requests_per_minute=10 ** 6)
    return DexScreenerClient()


def _norm(chain: str, address: str) -> str:
    return address.lower() if chain in EVM_CHAINS else address


def _pair_rows(chain: str, pairs: list[dict], wanted: set[str]) -> list[dict]:
    """Flatten pair objects into rows for each wanted token they contain."""
    rows = []
    for p in pairs or []:
        if not isinstance(p, dict):
            continue
        vol = ((p.get("volume") or {}).get("h24")) or 0.0
        liq = ((p.get("liquidity") or {}).get("usd")) or 0.0
        tx = (p.get("txns") or {}).get("h24") or {}
        for side in ("baseToken", "quoteToken"):
            addr = _norm(chain, str((p.get(side) or {}).get("address", "")))
            if addr in wanted:
                rows.append({
                    "chain": chain, "match_address": addr,
                    "pair_address": p.get("pairAddress"), "dex": p.get("dexId"),
                    "side": side, "volume_h24": float(vol), "liquidity_usd": float(liq),
                    "txns_h24": int((tx.get("buys") or 0) + (tx.get("sells") or 0)),
                    "pair_created_at": p.get("pairCreatedAt"), "url": p.get("url"),
                })
    return rows


def fetch_snapshot(cfg: Config, tokens: pd.DataFrame, tag: str, client: DexScreenerClient | None = None,
                   progress_every: int = 50) -> pd.DataFrame:
    """Query DexScreener for every coin in `tokens` (needs chain, match_address).

    Resumable: every response is appended to cache/dex_<tag>.jsonl, and a re-run
    skips what is already there. Returns one row per (coin, pool).
    """
    client = client or default_client(cfg, tag)
    log_path = cfg.cache(f"dex_{tag}.jsonl")
    done_batch: dict[tuple, int] = {}      # (chain, address) -> pairs in its batch response
    done_single: set[tuple] = set()
    rows: list[dict] = []
    if log_path.exists():
        with open(log_path) as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue                     # a half-written last line after an interruption
                wanted = set(rec["addresses"])
                rows += _pair_rows(rec["chain"], rec["pairs"], wanted)
                if rec["kind"] == "batch":
                    for a in rec["addresses"]:
                        done_batch[(rec["chain"], a)] = len(rec["pairs"])
                else:
                    done_single.add((rec["chain"], rec["addresses"][0]))

    todo = tokens[["chain", "match_address"]].drop_duplicates()
    with open(log_path, "a") as log:
        def record(kind, chain, addresses, pairs):
            log.write(json.dumps({"kind": kind, "chain": chain, "addresses": addresses,
                                  "pairs": pairs, "time": time.time()}) + "\n")
            log.flush()

        # Pass 1: batches of 30 addresses per chain
        n_req = 0
        for chain, grp in todo.groupby("chain"):
            addrs = [a for a in grp["match_address"] if (chain, a) not in done_batch]
            for i in range(0, len(addrs), BATCH):
                part = addrs[i:i + BATCH]
                pairs = client.get(f"/tokens/v1/{chain}/{','.join(part)}")
                record("batch", chain, part, pairs)
                rows += _pair_rows(chain, pairs, set(part))
                for a in part:
                    done_batch[(chain, a)] = len(pairs)
                n_req += 1
                if n_req % progress_every == 0:
                    print(f"  [{tag}] {chain}: {min(i + BATCH, len(addrs)):,}/{len(addrs):,} coins")

        # Pass 2: a batch response that hit the pair cap may have dropped pools, so
        # every coin from such a batch that is not already alive is asked for alone.
        pairs_df = pd.DataFrame(rows)
        alive_now = set()
        if len(pairs_df):
            ok = (pairs_df["volume_h24"] >= cfg.vol_threshold) & (pairs_df["liquidity_usd"] >= cfg.liq_threshold)
            alive_now = set(map(tuple, pairs_df.loc[ok, ["chain", "match_address"]].values))
        recheck = [k for k in map(tuple, todo.values)
                   if done_batch.get(k, 0) >= PAIR_CAP and k not in alive_now and k not in done_single]
        if recheck:
            print(f"  [{tag}] re-checking {len(recheck):,} coins from full batch responses one by one")
        for j, (chain, a) in enumerate(recheck, 1):
            pairs = client.get(f"/token-pairs/v1/{chain}/{a}")
            record("single", chain, [a], pairs)
            rows += _pair_rows(chain, pairs, {a})
            if j % (progress_every * 10) == 0:
                print(f"  [{tag}] re-checked {j:,}/{len(recheck):,}")

    cols = ["chain", "match_address", "pair_address", "dex", "side", "volume_h24",
            "liquidity_usd", "txns_h24", "pair_created_at", "url"]
    pairs_df = pd.DataFrame(rows, columns=cols).drop_duplicates(["chain", "match_address", "pair_address"])
    pairs_df.to_parquet(cfg.cache(f"dex_{tag}_pairs.parquet"), index=False)
    print(f"  [{tag}] done: {len(todo):,} coins, {len(pairs_df):,} coin-pool rows, "
          f"{client.n_calls:,} API calls this run")
    return pairs_df


def summarise_snapshot(tokens: pd.DataFrame, pairs: pd.DataFrame, vol_thr: float, liq_thr: float) -> pd.DataFrame:
    """One row per coin: found on DexScreener, best pool, alive under the thresholds."""
    key = ["chain", "match_address"]
    out = tokens[["token_id"] + key].drop_duplicates("token_id").copy()
    if len(pairs) == 0:
        return out.assign(found=False, n_pools=0, max_volume_h24=0.0, max_liquidity_usd=0.0, alive=False)[
            ["token_id", "found", "n_pools", "max_volume_h24", "max_liquidity_usd", "alive"]]
    p = pairs.copy()
    p["ok"] = (p["volume_h24"] >= vol_thr) & (p["liquidity_usd"] >= liq_thr)
    if vol_thr <= 0:                      # "$0 cut-off" means any trade at all
        p["ok"] = (p["volume_h24"] > 0) & (p["liquidity_usd"] >= liq_thr)
    agg = p.groupby(key).agg(n_pools=("pair_address", "nunique"), max_volume_h24=("volume_h24", "max"),
                             max_liquidity_usd=("liquidity_usd", "max"), alive=("ok", "any")).reset_index()
    out = out.merge(agg, on=key, how="left")
    out["found"] = out["n_pools"].fillna(0) > 0
    out["n_pools"] = out["n_pools"].fillna(0).astype(int)
    out["alive"] = out["alive"].eq(True)
    for c in ["max_volume_h24", "max_liquidity_usd"]:
        out[c] = out[c].fillna(0.0)
    return out[["token_id", "found", "n_pools", "max_volume_h24", "max_liquidity_usd", "alive"]]


def available_snapshots(cfg: Config) -> list[str]:
    return [t for t in cfg.snapshot_tags if cfg.cache(f"dex_{t}_pairs.parquet").exists()]


def build_labels(cfg: Config, tokens: pd.DataFrame, vol_thr: float | None = None,
                 liq_thr: float | None = None, save: bool = True) -> pd.DataFrame:
    """Combine the snapshots into the survival label (alive in every snapshot)."""
    vol_thr = cfg.vol_threshold if vol_thr is None else vol_thr
    liq_thr = cfg.liq_threshold if liq_thr is None else liq_thr
    tags = available_snapshots(cfg)
    if not tags:
        raise FileNotFoundError("No DexScreener snapshot yet. Run fetch_snapshot(cfg, tokens, 'a') first.")
    lab = tokens[["token_id"]].drop_duplicates().copy()
    for t in tags:
        s = summarise_snapshot(tokens, pd.read_parquet(cfg.cache(f"dex_{t}_pairs.parquet")), vol_thr, liq_thr)
        lab = lab.merge(s.add_suffix(f"_{t}").rename(columns={f"token_id_{t}": "token_id"}), on="token_id")
    lab["survive"] = np.logical_and.reduce([lab[f"alive_{t}"] for t in tags]).astype(int)
    lab["found_any"] = np.logical_or.reduce([lab[f"found_{t}"] for t in tags])
    lab["n_snapshots"] = len(tags)
    if save:
        lab.to_parquet(cfg.cache("labels.parquet"), index=False)
        note = "" if len(tags) >= 2 else "  (PROVISIONAL: only one snapshot so far)"
        print(f"Labels from {len(tags)} snapshot(s){note}: {lab['survive'].mean():.1%} of "
              f"{len(lab):,} coins survive; {lab['found_any'].mean():.1%} still listed on DexScreener.")
        if len(tags) >= 2:
            a, b = (lab[f"alive_{t}"] for t in tags[:2])
            print(f"  alive in first check only: {(a & ~b).sum():,}; second only: {(~a & b).sum():,}; both: {(a & b).sum():,}")
    return lab


def load_labels(cfg: Config) -> pd.DataFrame:
    return pd.read_parquet(cfg.cache("labels.parquet"))


def sensitivity_table(cfg: Config, tokens: pd.DataFrame) -> pd.DataFrame:
    """Survival rate under other volume / liquidity cut-offs."""
    rows = []
    for vol in (0, 100, 1000):
        for liq in (0, 1000, 10000):
            lab = build_labels(cfg, tokens, vol_thr=vol, liq_thr=liq, save=False)
            rows.append({"volume_cutoff_usd": vol, "liquidity_cutoff_usd": liq,
                         "survival_rate": lab["survive"].mean(), "n_survivors": int(lab["survive"].sum())})
    t = pd.DataFrame(rows)
    t.to_csv(cfg.out_dir / "label_sensitivity.csv", index=False)
    return t


def audit_sample(cfg: Config, tokens: pd.DataFrame, n: int = 50) -> pd.DataFrame:
    """Random coins DexScreener could not find, with links for a manual check."""
    lab = load_labels(cfg).merge(tokens[["token_id", "chain", "address", "name", "symbol"]], on="token_id")
    pool = lab[~lab["found_any"]]
    s = pool.sample(min(n, len(pool)), random_state=cfg.seed).copy()
    s["dexscreener_url"] = "https://dexscreener.com/" + s["chain"] + "/" + s["address"]
    s["explorer_url"] = [EXPLORERS[c].format(a=a) for c, a in zip(s["chain"], s["address"])]
    s["manual_verdict"] = ""     # fill in by hand: dead / alive / unclear
    s["notes"] = ""
    out = s[["token_id", "name", "symbol", "chain", "dexscreener_url", "explorer_url", "manual_verdict", "notes"]]
    out.to_csv(cfg.out_dir / "label_audit_sample.csv", index=False)
    print(f"Wrote {len(out)} coins to check by hand: {cfg.out_dir / 'label_audit_sample.csv'}")
    return out
