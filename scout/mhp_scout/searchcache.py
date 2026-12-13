"""On-disk cache of search results, so repeated eval runs don't send the same queries to the search
service again (SearXNG's upstream engines rate-limit repeated traffic). Only non-empty results are kept."""
import hashlib
import json
import os
import time

from . import mhp_search
from .config import CACHE_DIR

DIR = CACHE_DIR / "search"


def _hours() -> float:
    try:
        return float(os.environ.get("SCOUT_SEARCH_CACHE_HOURS", "24"))
    except ValueError:
        return 24.0


def _path(provider: str, query: str, count: int = 8):
    # The result count is part of the key (except the old default of 8), so entries saved with 8 results are
    # not reused when Scout asks for 30.
    tag = provider if count == 8 else f"{provider}#{count}"
    key = hashlib.sha256(f"{tag}\n{query.strip().lower()}".encode("utf-8")).hexdigest()[:32]
    return DIR / f"{key}.json"


def get(provider: str, query: str, count: int = 8):
    """Cached hits for this query if fresh enough, else None."""
    p = _path(provider, query, count)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if time.time() - d.get("saved_at", 0) > _hours() * 3600:
        return None
    return [mhp_search.Hit(**h) for h in d.get("hits", [])] or None


def put(provider: str, query: str, hits, count: int = 8) -> None:
    if not hits:
        return
    try:
        DIR.mkdir(parents=True, exist_ok=True)
        _path(provider, query, count).write_text(json.dumps({
            "provider": provider, "query": query, "count": count, "saved_at": time.time(),
            "hits": [{"url": h.url, "title": h.title, "snippet": h.snippet, "rank": h.rank} for h in hits]}),
            encoding="utf-8")
    except OSError:
        pass


# ---- plans: the planner's sub-questions and queries, saved per question so code-only reruns send the
# same searches (and hit this search cache) instead of new, differently worded ones.
PLANS = CACHE_DIR / "plans"


def _plan_path(question: str, prompt: str, model: str):
    key = hashlib.sha256(f"{question.strip()}\n{model}\n{prompt}".encode("utf-8")).hexdigest()[:32]
    return PLANS / f"{key}.json"


def get_plan(question: str, prompt: str, model: str):
    try:
        d = json.loads(_plan_path(question, prompt, model).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if time.time() - d.get("saved_at", 0) > _hours() * 3600:
        return None
    return d.get("plan")


def put_plan(question: str, prompt: str, model: str, plan: dict) -> None:
    try:
        PLANS.mkdir(parents=True, exist_ok=True)
        _plan_path(question, prompt, model).write_text(
            json.dumps({"question": question, "model": model, "saved_at": time.time(), "plan": plan}),
            encoding="utf-8")
    except OSError:
        pass
