"""Frozen "mini web" for repeatable grading: a fixed set of made-up pages (relevant sources, junk, outdated
versions and planted conflicts) plus a built-in search stand-in that ranks them. With it, a grading run sends
nothing to the internet: search and page fetches both come from the corpus, so the same question gets the same
search results every time and the grade reflects Scout's reasoning, not what a search vendor returned that day.
Live SearXNG stays the demo mode.

Turn it on with SCOUT_SEARCH=minweb (or --minweb on ask / eval_entry). The corpus folder defaults to
..\\shared\\datasets\\scout\\minweb\\pages and can be moved with SCOUT_MINWEB_DIR.

Page files are UTF-8 text: header lines "key: value" (url, title, published), a line "---", then the page text.
Addresses use the reserved .test domain ("cms.gov.minweb.test"), so they can never be mistaken for real pages;
Scout's tiering reads the part before ".minweb.test" (tiers.host_of), so source quality rules still apply."""
import hashlib
import math
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .config import SHARED_DIR

SUFFIX = ".minweb.test"
PROVIDER = "minweb"
_WORD = re.compile(r"[a-z0-9][a-z0-9\-%]*")
_STOP = set("the a an of to in for on and or by with at as is are was be it its this that from".split())


def active() -> bool:
    return os.environ.get("SCOUT_SEARCH", "").strip().lower() == PROVIDER


def corpus_dir() -> Path:
    d = os.environ.get("SCOUT_MINWEB_DIR", "").strip()
    return Path(d) if d else SHARED_DIR / "datasets" / "scout" / "minweb" / "pages"


def _tokens(text: str) -> list[str]:
    return [w for w in _WORD.findall((text or "").lower()) if w not in _STOP]


class Corpus:
    def __init__(self, folder: Path | None = None):
        self.folder = folder or corpus_dir()
        self.pages: dict[str, dict] = {}
        for f in sorted(self.folder.glob("*.txt")):
            head, _, body = f.read_text(encoding="utf-8").partition("\n---\n")
            meta = {}
            for line in head.splitlines():
                k, _, v = line.partition(":")
                if k.strip():
                    meta[k.strip().lower()] = v.strip()
            url = meta.get("url", "")
            if not url:
                continue
            self.pages[url] = {"url": url, "title": meta.get("title", ""), "published": meta.get("published", ""),
                               "text": body.strip(), "file": f.name}
        # Search index: title words count three times, address words twice, page words once.
        self._tf: dict[str, Counter] = {}
        df: Counter = Counter()
        for url, p in self.pages.items():
            tf = Counter(_tokens(p["text"]))
            for w in _tokens(p["title"]):
                tf[w] += 3
            for w in _tokens(re.sub(r"[/\-_.]+", " ", url.split("://", 1)[-1].replace(SUFFIX, ""))):
                tf[w] += 2
            self._tf[url] = tf
            df.update(set(tf))
        n = max(1, len(self.pages))
        self._idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}
        self._len = {u: sum(tf.values()) for u, tf in self._tf.items()}
        self._avg = (sum(self._len.values()) / n) if self.pages else 1.0

    def search(self, query: str, count: int = 30) -> list[tuple[str, str, str]]:
        """BM25 ranking over the corpus; ties break by address so results never change between runs.
        Returns (url, title, snippet) for every page that shares a word with the query, best first."""
        q = [w for w in _tokens(query.replace("site:", " ")) if w in self._idf]
        k1, b = 1.2, 0.75
        scored = []
        for url, tf in self._tf.items():
            s = 0.0
            for w in set(q):
                f = tf.get(w, 0)
                if f:
                    s += self._idf[w] * f * (k1 + 1) / (f + k1 * (1 - b + b * self._len[url] / self._avg))
            if s > 0:
                scored.append((-round(s, 6), url))
        scored.sort()
        out = []
        for _, url in scored[:count]:
            p = self.pages[url]
            out.append((url, p["title"], p["text"][:200].replace("\n", " ")))
        return out

    def page(self, url: str):
        """The page as Scout's fetcher would return it; an address outside the corpus is a 404."""
        from .fetch import Page
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        p = self.pages.get(url) or self.pages.get(url.rstrip("/")) or self.pages.get(url + "/")
        if not p:
            return Page(url, url, 404, "", now, "", "", "", "", False, "HTTP 404 (not in the frozen corpus)")
        text = p["text"]
        h = hashlib.sha256(text.encode()).hexdigest()
        return Page(url, p["url"], 200, "text/html", now, p["title"], text, h, h, len(text) > 200, "", text)


_CORPUS: Corpus | None = None


def corpus() -> Corpus:
    global _CORPUS
    if _CORPUS is None or _CORPUS.folder != corpus_dir():
        _CORPUS = Corpus()
    return _CORPUS
