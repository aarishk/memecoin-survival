"""Read exact October Common Crawl captures using public byte-range files."""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
import time
from bisect import bisect_left, bisect_right
from datetime import datetime, timezone
from pathlib import Path

import requests

from .webtext import html_to_text, is_readable, truncate_words

BASE = "https://data.commoncrawl.org/"
CRAWL = "CC-MAIN-2024-42"
INDEX_PATH = f"cc-index/collections/{CRAWL}/indexes/"
INDEX_BYTES = 121_395_065
MAX_BYTES = 2 * 1024 * 1024


class CommonCrawl:
    """A sparse lookup in the crawl index, with verified response record metadata."""

    def __init__(self, index: Path, session=None, gap=1.5):
        self.session = session if session is not None else requests.Session()
        self.gap = gap
        self.next_request = 0.0
        if not index.is_file():
            temp = index.with_suffix(".partial")
            with self.session.get(BASE + INDEX_PATH + "cluster.idx?download=1", stream=True,
                                  allow_redirects=False, timeout=30) as response:
                response.raise_for_status()
                if response.status_code != 200:
                    raise ValueError("Common Crawl did not serve the complete October index.")
                with temp.open("wb") as stream:
                    for chunk in response.iter_content(1024 * 1024):
                        stream.write(chunk)
            if temp.stat().st_size != INDEX_BYTES:
                raise ValueError("Common Crawl October index length mismatch.")
            temp.replace(index)
        self.starts, self.ranges = [], []
        with index.open("rb") as stream:
            for row in stream:
                key, file, offset, length, _ordinal = row.rstrip(b"\n").split(b"\t", 4)
                self.starts.append(key)
                self.ranges.append((file, int(offset), int(length)))

    def get_range(self, path, offset, length):
        end = offset + length - 1
        time.sleep(max(0, self.next_request - time.monotonic()))
        self.next_request = time.monotonic() + self.gap
        with self.session.get(BASE + path, headers={"Range": f"bytes={offset}-{end}"}, stream=True,
                              timeout=20, allow_redirects=False) as response:
            if response.status_code == 429:
                raise RuntimeError("Common Crawl rate limit reached; resume later from the journal.")
            response.raise_for_status()
            expected = f"bytes {offset}-{end}/"
            if response.status_code != 206 or not response.headers.get("Content-Range", "").startswith(expected):
                raise ValueError("Common Crawl did not serve the requested byte range.")
            data = response.content
        if len(data) != length:
            raise ValueError("Common Crawl byte range was truncated.")
        return data

    def captures(self, key: bytes):
        prefix = key + b" "
        lo = max(0, bisect_left(self.starts, prefix) - 1)
        hi = bisect_right(self.starts, prefix + b"\xff")
        for file, offset, length in self.ranges[lo:hi]:
            if not re.fullmatch(rb"cdx-\d+\.gz", file):
                raise ValueError("Unexpected Common Crawl shard.")
            data = self.get_range(INDEX_PATH + file.decode(), offset, length)
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as decompressed:
                for line in decompressed:
                    if line.startswith(prefix):
                        _, stamp, meta = line.split(b" ", 2)
                        if stamp.startswith(b"202410"):
                            yield stamp.decode(), json.loads(meta)

    def capture(self, url):
        from surt import surt
        from warcio.archiveiterator import ArchiveIterator

        from .october_archive import project_host

        host = project_host(url)
        if not host:
            return {"status": "invalid_source_url"}
        captures = sorted(self.captures(surt(url).encode()),
                          key=lambda row: abs(int(row[0][:8]) - 20241015))
        status = "no_october_match"
        for _, row in captures[:10]:
            path = row["filename"]
            if (row.get("status") != "200" or row.get("mime-detected", row.get("mime")) != "text/html"
                    or project_host(row.get("url", "")) != host
                    or not re.fullmatch(rf"crawl-data/{CRAWL}/segments/[^/]+/warc/CC-MAIN-[\w.-]+\.warc\.gz", path)):
                continue
            offset, size = int(row["offset"]), int(row["length"])
            if size > MAX_BYTES or size <= 0 or offset < 0:
                continue
            raw = self.get_range(path, offset, size)
            for record in ArchiveIterator(io.BytesIO(raw)):
                if record.rec_type != "response" or record.rec_headers.get_header("WARC-Truncated"):
                    continue
                if not record.http_headers or record.http_headers.get_statuscode() != "200":
                    continue
                target = record.rec_headers.get_header("WARC-Target-URI")
                if not target or project_host(target) != host or surt(target) != surt(url):
                    continue
                stamp = record.rec_headers.get_header("WARC-Date")
                when = datetime.fromisoformat(stamp) if stamp else None
                when = when.astimezone(timezone.utc) if when and when.tzinfo else None
                if not when or not when.tzinfo or when.strftime("%Y%m") != "202410":
                    continue
                html = record.content_stream().read(MAX_BYTES + 1)
                if len(html) > MAX_BYTES:
                    continue
                text = truncate_words(html_to_text(html.decode("utf-8", errors="replace")), 1200)
                readable, status = is_readable(text, 40)
                if readable:
                    return {"status": "readable", "capture_url": f"{BASE}{path}#bytes={offset}-{offset + size - 1}",
                            "capture_utc": when.isoformat(), "html_sha256": hashlib.sha256(html).hexdigest(),
                            "text": text, "text_sha256": hashlib.sha256(text.encode()).hexdigest()}
        return {"status": status}
