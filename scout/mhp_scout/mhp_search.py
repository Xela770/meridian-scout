"""mhp_search: pluggable web search for Scout. Owner: Architect.

VERSION = "1.0.1"  (copy into your package; ask @Architect for changes)

Scout's model never searches by itself any more. Scout's code asks the model
for search queries (through mhp_llm), calls search() here, then fetches and
reads the pages with its own fetcher exactly as before.

Choose the provider in api-keys.env (default searxng [ALEX 2026-12-10]):
  MHP_SEARCH_PROVIDER=searxng | brave | tavily
  BRAVE_API_KEY=...        brave:   $5 per 1,000 searches, $5 free credit a month
  TAVILY_API_KEY=...       tavily:  1,000 free searches a month, then $0.008 each
  SEARXNG_URL=http://127.0.0.1:8888   searxng: your own search server, free, no key
                                      (settings.yml must enable the json format, or it returns 403)
Prices checked 2026-12-10. cost_usd is counted at full price (free credit ignored)
so spend caps stay conservative.
Dependency: requests.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass

VERSION = "1.0.1"

PRICE_PER_SEARCH = {"brave": 0.005, "tavily": 0.008, "searxng": 0.0}
DEFAULT_SEARXNG_URL = "http://127.0.0.1:8888"


class SearchError(Exception):
    code = "SEARCH_ERROR"


@dataclass
class Hit:
    url: str
    title: str
    snippet: str
    rank: int


@dataclass
class SearchResult:
    provider: str
    query: str
    hits: list[Hit]
    cost_usd: float
    latency_ms: int


def provider() -> str:
    return (os.environ.get("MHP_SEARCH_PROVIDER") or "searxng").strip().lower()


def available() -> bool:
    p = provider()
    if p == "searxng":
        return True                       # local server; URL defaults to DEFAULT_SEARXNG_URL
    need = {"brave": "BRAVE_API_KEY", "tavily": "TAVILY_API_KEY"}.get(p)
    return bool(need and os.environ.get(need))


def search(query: str, *, count: int = 8, timeout: float = 20.0) -> SearchResult:
    import requests
    p = provider()
    t0 = time.monotonic()
    if not available():
        raise SearchError(f"search provider '{p}' is not configured in api-keys.env")
    try:
        if p == "brave":
            r = requests.get("https://api.search.brave.com/res/v1/web/search",
                             params={"q": query, "count": count},
                             headers={"X-Subscription-Token": os.environ["BRAVE_API_KEY"],
                                      "Accept": "application/json"}, timeout=timeout)
            r.raise_for_status()
            items = (r.json().get("web") or {}).get("results", [])
            hits = [Hit(i.get("url", ""), i.get("title", ""), i.get("description", ""), n)
                    for n, i in enumerate(items, 1)]
        elif p == "tavily":
            r = requests.post("https://api.tavily.com/search",
                              json={"query": query, "max_results": count, "search_depth": "basic"},
                              headers={"Authorization": f"Bearer {os.environ['TAVILY_API_KEY']}"},
                              timeout=timeout)
            r.raise_for_status()
            hits = [Hit(i.get("url", ""), i.get("title", ""), i.get("content", ""), n)
                    for n, i in enumerate(r.json().get("results", []), 1)]
        elif p == "searxng":
            base = (os.environ.get("SEARXNG_URL") or DEFAULT_SEARXNG_URL).rstrip("/")
            r = requests.get(f"{base}/search", params={"q": query, "format": "json"}, timeout=timeout)
            r.raise_for_status()
            hits = [Hit(i.get("url", ""), i.get("title", ""), i.get("content", ""), n)
                    for n, i in enumerate(r.json().get("results", [])[:count], 1)]
        else:
            raise SearchError(f"unknown MHP_SEARCH_PROVIDER '{p}' (searxng | brave | tavily)")
    except SearchError:
        raise
    except Exception as e:
        raise SearchError(f"{p}: {type(e).__name__}: {e}")
    return SearchResult(p, query, [h for h in hits if h.url], PRICE_PER_SEARCH.get(p, 0.0),
                        int((time.monotonic() - t0) * 1000))
