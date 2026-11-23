"""Optional larger-model reference: Llama-3.3-70B on Groq's free tier, zero-shot.

Free-tier limits when this was written (check console.groq.com for yours):
30 requests/minute, 1,000 requests/day, 12,000 tokens/minute, 100,000 tokens/day.
About 500 tokens per coin means roughly 200 coins a day, so this run is
resumable: when the daily limit is hit it saves progress and stops.
"""
from __future__ import annotations

import json
import os
import re
import time

import pandas as pd

from .config import GROQ_MODEL, GROQ_URL, Config
from .prompts import ANSWER_SCORE, build_user_prompt

NUM_RE = re.compile(r"(?<![\d.])(\d{1,3})(?:\.\d+)?(?![\d])")


def parse_score(reply: str) -> float | None:
    """First number from 0 to 100 in the reply, as a 0-1 score."""
    for m in NUM_RE.finditer(reply or ""):
        v = float(m.group(0))
        if 0 <= v <= 100:
            return v / 100.0
    return None


def _call_groq(prompt: str, api_key: str, model: str) -> tuple[str | None, str]:
    """Returns (reply, status) where status is 'ok', 'daily_limit' or 'error'."""
    import requests

    body = {"model": model, "temperature": 0, "max_tokens": 6,
            "messages": [{"role": "system", "content": "You are a careful financial risk analyst."},
                         {"role": "user", "content": prompt}]}
    for attempt in range(6):
        try:
            r = requests.post(GROQ_URL, json=body, timeout=60,
                              headers={"Authorization": f"Bearer {api_key}"})
        except Exception:
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code == 200:
            return r.json()["choices"][0]["message"]["content"], "ok"
        if r.status_code == 429:
            msg = r.text.lower()
            wait = float(r.headers.get("retry-after", 0) or 0)
            if "per day" in msg or "tpd" in msg or "rpd" in msg or wait > 300:
                return None, "daily_limit"
            time.sleep(max(wait, 10 * (attempt + 1)))
            continue
        if r.status_code >= 500:
            time.sleep(10 * (attempt + 1))
            continue
        raise RuntimeError(f"Groq returned HTTP {r.status_code}: {r.text[:300]}")
    return None, "error"


def run_groq(cfg: Config, df: pd.DataFrame, api_key: str | None = None, splits: tuple = ("test",),
             max_words: int = 250, seconds_between_calls: float = 3.0, limit: int | None = None,
             responder=None, model: str = GROQ_MODEL) -> pd.DataFrame:
    """Zero-shot 0-100 survival score for the test coins. Writes predictions/llama70b_zero.csv."""
    tag = "llama70b_zero"
    if responder is None:
        api_key = api_key or os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise ValueError("Set GROQ_API_KEY (free key from console.groq.com) or pass api_key=...")
    target = df[df["split"].isin(splits)].reset_index(drop=True)
    if limit:
        target = target.head(limit)
    cache = cfg.cache(f"lm_{tag}.jsonl")
    done = {}
    if cache.exists():
        for line in open(cache):
            try:
                rec = json.loads(line)
                done[rec["token_id"]] = rec
            except json.JSONDecodeError:
                pass
    stopped = False
    with open(cache, "a") as f:
        for i, coin in enumerate(target.to_dict("records"), 1):
            if coin["token_id"] in done:
                continue
            prompt = build_user_prompt(coin, "zero", None, max_words, 0, answer=ANSWER_SCORE)
            if responder is not None:
                reply, status = responder(prompt), "ok"
            else:
                reply, status = _call_groq(prompt, api_key, model)
                time.sleep(seconds_between_calls)
            if status == "daily_limit":
                stopped = True
                break
            rec = {"token_id": coin["token_id"], "reply": reply, "score": parse_score(reply or "")}
            f.write(json.dumps(rec) + "\n")
            f.flush()
            done[coin["token_id"]] = rec
            if i % 25 == 0:
                print(f"  [{tag}] {len(done)}/{len(target)}")
    out = target[["token_id", "split"]].copy()
    out["score"] = [(done.get(t) or {}).get("score") for t in out["token_id"]]
    n_ok = int(out["score"].notna().sum())
    out.dropna(subset=["score"]).to_csv(cfg.preds_dir / f"{tag}.csv", index=False)
    if stopped:
        print(f"[{tag}] daily Groq limit reached: {n_ok}/{len(out)} coins scored so far. "
              "Progress is saved; run this cell again tomorrow to continue.")
    else:
        failed = int(sum(1 for t in out["token_id"] if t in done and done[t].get("score") is None))
        print(f"[{tag}] scored {n_ok}/{len(out)} coins" + (f"; {failed} replies had no usable number." if failed else "."))
    return out
