"""One-time download of Trading Strategy's pair list and daily candles for the registered validation test
(tradingstrategy-validation/preregistration.md). The API key is read from the local key file and never printed.
Usage: python -I fetch_tradingstrategy.py list | pairs | candles_1d"""
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

API = "https://tradingstrategy.ai/api"
RAW = Path(__file__).resolve().parent / "tradingstrategy-validation" / "raw"
TARGETS = {"pairs": ("pair_universe", "pair_universe.parquet"),
           "candles_1d": ("candles_1d", "candles_1d.parquet")}


def session():
    line = next(l for l in (Path.home() / "Downloads" / "TExt.txt").read_text().splitlines()
                if "tradingstrategy" in l.lower())
    key = re.search(r"secret-token:tradingstrategy-[A-Za-z0-9]+", line).group()
    s = requests.Session()
    s.headers.update({"Authorization": key, "User-Agent": "course-research-client"})
    return s


def list_datasets(s):
    r = s.get(f"{API}/datasets", timeout=60)
    print("HTTP", r.status_code, r.headers.get("content-type"))
    r.raise_for_status()
    for d in r.json():
        link = d.get("download_link") or d.get("link") or ""
        print({k: v for k, v in d.items() if k not in ("download_link", "link")} | ({"link_host": urlparse(link).netloc} if link else {}))


def download(s, target):
    designation, name = TARGETS[target]
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / name
    if path.exists():
        raise FileExistsError(path)
    listing = s.get(f"{API}/datasets", timeout=60)
    listing.raise_for_status()
    entry = next(d for d in listing.json() if d["designation"] == designation)
    endpoint = entry["download_link"]
    tmp = path.with_suffix(".part")
    digest, size, start = hashlib.sha256(), 0, time.time()
    with s.get(endpoint, stream=True, timeout=120) as r:
        print("HTTP", r.status_code, "final host", urlparse(r.url).netloc, "length", r.headers.get("content-length"), flush=True)
        r.raise_for_status()
        with tmp.open("wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                digest.update(chunk)
                size += len(chunk)
    tmp.replace(path)
    record = {"target": target, "designation": designation, "listed_bytes": entry["size"],
              "listed_entries": entry["entries"], "listed_last_updated_at": entry["last_updated_at"],
              "file": name, "bytes": size, "sha256": digest.hexdigest(),
              "downloaded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "seconds": round(time.time() - start)}
    with (RAW.parent / "downloads.jsonl").open("a") as log:
        log.write(json.dumps(record) + "\n")
    print(record, flush=True)


if __name__ == "__main__":
    s = session()
    list_datasets(s) if sys.argv[1] == "list" else download(s, sys.argv[1])
