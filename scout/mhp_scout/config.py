"""Settings. Keys arrive in the environment from ..\\shared\\mhp-run.cmd (Alex's vault) and are never printed;
api-keys.env holds settings only and never overwrites a key the launcher supplied."""
import os
from dataclasses import dataclass
from pathlib import Path

from . import mhp_llm

SCOUT_DIR = Path(__file__).resolve().parents[1]
SHARED_DIR = SCOUT_DIR.parent / "shared"
CACHE_DIR = SCOUT_DIR / "cache"
OUT_DIR = SCOUT_DIR / "out"

# The model layer finds models.csv through MHP_SHARED_DIR (shared/model-layer/models.csv).
os.environ.setdefault("MHP_SHARED_DIR", str(SHARED_DIR))
mhp_llm.load_env(SHARED_DIR / "api-keys.env")

# Search default [ALEX 2026-12-10]: SearXNG self-hosted on Alex's PC (free, no key, no rate-limited API).
# Brave and Tavily stay available by setting MHP_SEARCH_PROVIDER in api-keys.env.
os.environ.setdefault("MHP_SEARCH_PROVIDER", "searxng")
SEARXNG_CANDIDATES = ("http://127.0.0.1:8888", "http://127.0.0.1:8080", "http://localhost:8888", "http://localhost:8080")


def ensure_searxng() -> bool:
    """For SearXNG: check the server is reachable. Uses SEARXNG_URL if set, else tries the usual local
    ports and sets SEARXNG_URL to the one that answers. First asks /healthz and /config, which send nothing
    to the upstream search engines; only if neither answers does it try one JSON search (20 s timeout,
    because SearXNG waits for its slowest upstream engine). Any HTTP 200 counts, however few results.
    Local addresses bypass any system proxy. Needs search.formats to include json in settings.yml."""
    import requests
    given = os.environ.get("SEARXNG_URL", "").strip().rstrip("/")
    s = requests.Session()
    s.trust_env = False                      # 127.0.0.1 / localhost: never through a proxy
    for base in ([given] if given else list(SEARXNG_CANDIDATES)):
        for path, params, timeout in (("/healthz", None, 5), ("/config", None, 5),
                                      ("/search", {"q": "cms", "format": "json"}, 20)):
            try:
                r = s.get(f"{base}{path}", params=params, timeout=timeout)
            except requests.RequestException:
                continue                     # slow or missing endpoint: try the next check
            if r.status_code == 200:
                if path == "/search":
                    try:
                        r.json()
                    except ValueError:
                        continue             # HTML answer: json format not enabled
                os.environ["SEARXNG_URL"] = base
                return True
    return False


# Roles (provider is config, not code). --model <ref> replaces ROLE_MAIN for a run.
ROLE_MAIN = "default"     # extraction, support check, conflicts, briefing
ROLE_FAST = "fast"        # planning sub-questions and writing search queries


def _f(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Limits:
    """Per-question limits [ALEX 2026-12-09]."""
    max_searches: int = 12
    max_pages: int = 10
    usd_per_question: float = 0.75   # Scout's own stop; search cost counts too
    seconds_target: int = 180        # soft time target; once past it, fetching stops (after at least 8 pages)


def limits() -> Limits:
    # MHP_MAX_USD_PER_RUN is read as a per-question ceiling [ALEX]; Scout's own stop is lower.
    shared_cap = _f("MHP_MAX_USD_PER_RUN", 2.00)
    own = _f("SCOUT_MAX_USD_PER_QUESTION", 0.75)
    return Limits(usd_per_question=min(own, shared_cap))


USER_AGENT = "MHP-Scout/0.2 (research prototype; polite fetcher; synthetic-client demo)"


def shelved_reason(main_ref: str) -> str | None:
    """None if a live run is possible. Otherwise the step is shelved, not a crash (standing rule)."""
    from . import mhp_search
    missing = []
    for ref in (main_ref, ROLE_FAST):
        if not mhp_llm.has_credentials(ref):
            missing.append(f"model credentials for {mhp_llm.resolve(ref)}")
    from . import minweb
    if minweb.active():
        if not minweb.corpus().pages:
            missing.append(f"the frozen corpus (no pages in {minweb.corpus_dir()})")
    elif mhp_search.provider() == "searxng":
        if not ensure_searxng():
            missing.append("a reachable SearXNG server (none answered /healthz, /config, or a JSON search within 20 s at SEARXNG_URL or on 127.0.0.1:8888 / :8080; "
                           "start it, enable the json format, or set SEARXNG_URL in api-keys.env)")
    elif not mhp_search.available():
        missing.append(f"search provider '{mhp_search.provider()}' settings")
    if missing:
        return ("SHELVED: missing " + "; ".join(missing) + ". Keys come from the vault: start the command "
                "through ..\\shared\\mhp-run.cmd (settings live in ..\\shared\\api-keys.env).")
    return None
