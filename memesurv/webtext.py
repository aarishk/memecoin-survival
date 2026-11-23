"""Turn each coin's saved October 2024 website into clean, readable text."""
from __future__ import annotations

import hashlib
import re
import zipfile
from pathlib import Path

import pandas as pd

from .config import Config
from .data import find_file

# Pages that are not real project sites: parked domains, host errors, bot walls.
JUNK_PATTERNS = [
    r"domain (name )?(is|may be) for sale", r"buy this domain", r"this domain (has expired|is parked|name is registered)",
    r"domain parking", r"parked free", r"sedo(parking)?\b", r"hugedomains", r"godaddy\.com", r"namecheap",
    r"account (has been )?suspended", r"website (is )?(no longer|not) available", r"site not found",
    r"\b404\b.{0,30}not found", r"page not found", r"403 forbidden", r"access denied", r"error 10\d\d",
    r"checking (if the site connection is secure|your browser)", r"attention required", r"just a moment\.\.\.",
    r"enable javascript (and cookies )?to (continue|run this app|view)", r"verify you are (a )?human",
    r"web server is (down|returning an unknown error)", r"bad gateway", r"index of /",
    r"default web ?site page", r"welcome to nginx", r"apache2? (ubuntu )?default page",
    r"this (store|shop) is unavailable", r"deceptive site ahead", r"future home of",
]
JUNK_RE = re.compile("|".join(JUNK_PATTERNS), re.I)
WS_RE = re.compile(r"\s+")


def html_to_text(html: str) -> str:
    """Visible text of a page: title, meta description, then body text."""
    from bs4 import BeautifulSoup

    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:
        soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "template", "iframe"]):
        tag.decompose()
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    desc = ""
    for attrs in ({"name": "description"}, {"property": "og:description"}):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            desc = tag["content"].strip()
            break
    body = soup.body.get_text(" ", strip=True) if soup.body else soup.get_text(" ", strip=True)
    parts = [p for p in (title, desc, body) if p]
    return WS_RE.sub(" ", " . ".join(parts)).strip()


def truncate_words(text: str, n: int) -> str:
    words = text.split()
    return text if len(words) <= n else " ".join(words[:n])


def is_readable(text: str, min_words: int) -> tuple[bool, str]:
    n = len(text.split())
    if n < min_words:
        return False, "too_short"
    if JUNK_RE.search(text[:1500]) and n < 250:
        return False, "parked_or_blocked"
    letters = sum(ch.isalpha() for ch in text[:2000])
    if letters < 0.5 * min(len(text), 2000):
        return False, "not_text"
    return True, "ok"


class HtmlStore:
    """Reads saved pages from html_web_pages.zip (or from an unzipped folder)."""

    def __init__(self, cfg: Config):
        self.zip = None
        self.folder = None
        zpath = find_file(cfg, "html_web_pages.zip", required=False)
        if zpath is not None:
            self.zip = zipfile.ZipFile(zpath)
            self.names = [n for n in self.zip.namelist() if not n.endswith("/")]
        else:
            folders = [p for p in cfg.raw_dir.rglob("html_web_pages") if p.is_dir()]
            if not folders:
                raise FileNotFoundError("Neither html_web_pages.zip nor an html_web_pages folder was found.")
            self.folder = folders[0]
            self.names = [str(p.relative_to(self.folder)) for p in self.folder.rglob("*") if p.is_file()]
        self.by_name = {n.replace("\\", "/").lower(): n for n in self.names}
        self.by_base = {}
        for n in self.names:
            self.by_base.setdefault(n.replace("\\", "/").lower().rsplit("/", 1)[-1], n)

    def resolve(self, html_path: str, address: str) -> str | None:
        """Find the archive entry for a coin, tolerating different path prefixes."""
        p = str(html_path).replace("\\", "/").lower().lstrip("./")
        if p in self.by_name:
            return self.by_name[p]
        for i in range(1, p.count("/") + 1):          # drop leading folders one at a time
            tail = p.split("/", i)[-1]
            if tail in self.by_name:
                return self.by_name[tail]
        for name_l, name in self.by_name.items():      # ...or the archive has extra leading folders
            if name_l.endswith("/" + p):
                return name
        base = p.rsplit("/", 1)[-1]
        if base in self.by_base:
            return self.by_base[base]
        a = str(address).lower()
        if len(a) > 20:
            if not hasattr(self, "_by_addr"):
                self._by_addr = {}
                for n in self.names:
                    stem = n.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
                    self._by_addr.setdefault(stem.rsplit("_", 1)[-1], n)
            return self._by_addr.get(a)
        return None

    def read(self, name: str) -> str:
        raw = self.zip.read(name) if self.zip is not None else (self.folder / name).read_bytes()
        for enc in ("utf-8", "latin-1"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", errors="ignore")


def build_text_table(cfg: Config, master: pd.DataFrame, limit: int | None = None) -> pd.DataFrame:
    """Extract text for every active coin with a saved page. Cached to parquet."""
    cache = cfg.cache("website_text.parquet")
    if cache.exists() and limit is None:
        return pd.read_parquet(cache)
    store = HtmlStore(cfg)
    todo = master[master["active_2024"] & master["has_html"]]
    if limit:
        todo = todo.head(limit)
    rows, missing = [], 0
    for i, r in enumerate(todo.itertuples(index=False), 1):
        name = store.resolve(r.html_path, r.address)
        if name is None:
            missing += 1
            continue
        try:
            text = html_to_text(store.read(name))
        except Exception:
            text = ""
        text = truncate_words(text, 1200)                 # cap what we store
        ok, why = is_readable(text, cfg.min_words)
        core = re.sub(r"[^a-z ]", "", truncate_words(text, 300).lower())
        rows.append({"token_id": r.token_id, "text": text, "n_words": len(text.split()),
                     "readable": ok, "reject_reason": why,
                     "text_hash": hashlib.md5(core.encode()).hexdigest()})
        if i % 2000 == 0:
            print(f"  parsed {i:,}/{len(todo):,} pages")
    t = pd.DataFrame(rows, columns=["token_id", "text", "n_words", "readable", "reject_reason", "text_hash"])
    print(f"Website text: {len(t):,} pages parsed, {int(t['readable'].sum()):,} readable; "
          f"{missing:,} listed pages not found in the archive.")
    if len(t):
        print("  rejected:", t.loc[~t["readable"], "reject_reason"].value_counts().to_dict())
    if limit is None:
        t.to_parquet(cache, index=False)
    return t
