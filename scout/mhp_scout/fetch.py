"""Polite, cached fetching: robots.txt, honest User-Agent, 1 s per-host spacing, 2 retries max,
no paywall/login/CAPTCHA workarounds, provenance saved with every page."""
import hashlib
import io
import json
import time
import urllib.robotparser
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests
import trafilatura
from pypdf import PdfReader

from .config import CACHE_DIR, USER_AGENT

EXTRACTOR_VERSION = "v1"
TIMEOUT = (6, 20)        # connect, read seconds
RETRIES = 2
HOST_GAP_S = 1.0
MAX_BYTES = 25_000_000
GATED = ("sign in to continue", "subscribe to continue", "please log in", "verify you are human",
         "captcha", "access denied")


@dataclass
class Page:
    url: str
    final_url: str
    status: int
    content_type: str
    fetched_at: str
    title: str
    text: str            # extracted text; PDFs carry "[page N]" markers
    raw_sha256: str
    text_sha256: str
    ok: bool
    note: str = ""       # skip / failure reason
    raw_text: str = ""   # all visible text of the HTML (independent of the main-text extractor); PDFs: same as text


class Fetcher:
    def __init__(self, log=print):
        self.log = log
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf;q=0.9,*/*;q=0.5"})
        self._last_hit: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

    # ---------- governance ----------
    def _wait_host(self, host: str) -> None:
        gap = time.monotonic() - self._last_hit.get(host, 0)
        if gap < HOST_GAP_S:
            time.sleep(HOST_GAP_S - gap)
        self._last_hit[host] = time.monotonic()

    def allowed(self, url: str) -> bool:
        p = urlparse(url)
        root = f"{p.scheme}://{p.netloc}"
        if root not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                self._wait_host(p.netloc)
                r = self.session.get(root + "/robots.txt", timeout=TIMEOUT)
                if r.status_code >= 400:
                    rp = None          # no robots.txt -> allowed
                else:
                    rp.parse(r.text.splitlines())
            except requests.RequestException:
                rp = None
            self._robots[root] = rp
        rp = self._robots[root]
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    # ---------- cache ----------
    @staticmethod
    def _key(url: str) -> str:
        return hashlib.sha256(f"{url}|{EXTRACTOR_VERSION}".encode()).hexdigest()[:24]

    def cached(self, url: str) -> Page | None:
        f = CACHE_DIR / f"{self._key(url)}.json"
        if f.exists():
            d = json.loads(f.read_text(encoding="utf-8"))
            return Page(**{k: v for k, v in d.items() if k in Page.__dataclass_fields__})
        return None

    def _save(self, page: Page) -> None:
        f = CACHE_DIR / f"{self._key(page.url)}.json"
        f.write_text(json.dumps(asdict(page), ensure_ascii=False), encoding="utf-8")

    # ---------- fetch ----------
    def fetch(self, url: str, use_cache: bool = True, save: bool = True) -> Page:
        from . import minweb
        if minweb.active():                  # frozen grading corpus: never touches the network
            return minweb.corpus().page(url)
        if use_cache and (c := self.cached(url)) and c.ok:
            return c
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if not url.lower().startswith(("http://", "https://")):
            return Page(url, url, 0, "", now, "", "", "", "", False, "not http(s)")
        if not self.allowed(url):
            self.log(f"skip (robots.txt disallows): {url}")
            return Page(url, url, 0, "", now, "", "", "", "", False, "robots.txt disallows")
        host = urlparse(url).netloc
        resp, err = None, ""
        for attempt in range(RETRIES + 1):
            try:
                self._wait_host(host)
                resp = self.session.get(url, timeout=TIMEOUT, allow_redirects=True, stream=True)
                body = resp.raw.read(MAX_BYTES + 1, decode_content=True)
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < RETRIES:
                    time.sleep(2 * (attempt + 1))
                    continue
                break
            except requests.RequestException as e:
                err = type(e).__name__
                resp = None
                if attempt < RETRIES:
                    time.sleep(2 * (attempt + 1))
        if resp is None:
            return Page(url, url, 0, "", now, "", "", "", "", False, f"network error: {err}")
        ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        status, final = resp.status_code, resp.url
        if status in (401, 402, 403):
            return Page(url, final, status, ctype, now, "", "", "", "", False, "login/paywall/forbidden; not bypassed")
        if status >= 400:
            return Page(url, final, status, ctype, now, "", "", "", "", False, f"HTTP {status}")
        if len(body) > MAX_BYTES:
            return Page(url, final, status, ctype, now, "", "", "", "", False, "too large")
        raw_sha = hashlib.sha256(body).hexdigest()
        if ctype == "application/pdf" or final.lower().endswith(".pdf") or body[:5] == b"%PDF-":
            title, text, note = self._pdf(body)
            raw_text = text
        else:
            title, text, note = self._html(body, final)
            raw_text = self._visible_text(body)
        ok = len(text) > 200
        low = text[:3000].lower()
        if ok and len(text) < 2500 and any(g in low for g in GATED):
            ok, note = False, "gated page (login/paywall/CAPTCHA); not bypassed"
        page = Page(url, final, status, ctype, now, title, text, raw_sha,
                    hashlib.sha256(text.encode()).hexdigest(), ok, note if not ok else note or "", raw_text)
        if save and ok:
            self._save(page)
        return page

    @staticmethod
    def _html(body: bytes, url: str) -> tuple[str, str, str]:
        html = body.decode("utf-8", errors="replace")
        text = trafilatura.extract(html, url=url, include_comments=False, include_tables=True,
                                   favor_precision=True, deduplicate=True) or ""
        meta = trafilatura.extract_metadata(html, default_url=url)
        title = (meta.title if meta and meta.title else "") or url
        return title, text, "" if text else "no main text found"

    @staticmethod
    def _visible_text(body: bytes) -> str:
        """Plain visible text of the whole HTML page (scripts/styles removed), the way a simple checker sees it."""
        try:
            from lxml import html as lh
            doc = lh.fromstring(body)
            for bad in doc.xpath("//script|//style|//noscript|//template"):
                bad.drop_tree()
            return doc.text_content() or ""
        except Exception:
            return ""

    @staticmethod
    def _pdf(body: bytes) -> tuple[str, str, str]:
        try:
            reader = PdfReader(io.BytesIO(body))
        except Exception:
            return "", "", "unreadable PDF"
        parts = []
        for i, pg in enumerate(reader.pages, start=1):
            t = pg.extract_text() or ""
            if t.strip():
                parts.append(f"[page {i}]\n{t}")
        title = ""
        try:
            title = (reader.metadata.title or "") if reader.metadata else ""
        except Exception:
            pass
        text = "\n\n".join(parts)
        return title, text, "" if text else "PDF has no text layer (OCR not used)"
