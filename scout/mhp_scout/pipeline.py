"""Scout research loop: plan -> search -> fetch -> extract quoted claims -> check quotes on the page ->
re-fetch and re-check -> separate support check -> conflicts -> one-page briefing."""
import os
import re
import time
from datetime import datetime, timezone

from . import conflicts as conflicts_mod, llm, mhp_llm, mhp_search, minweb, ranking, searchcache
from .config import ROLE_FAST, ROLE_MAIN, SHARED_DIR, limits
from .costs import BudgetExceeded, CostMeter, estimate
from .fetch import Fetcher
from .textutil import exact_span, key_terms, keywords, numbers, quote_in_block, quote_in_raw, top_passages, uncovered_words, years
from .tiers import TIER_LABEL, host_of, tier_for

DISCLAIMER = "Not legal advice. This briefing summarizes public sources for planning purposes only."

# ---------------- JSON schemas for structured output ----------------
PLAN_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["in_scope", "scope_note", "public_sources", "limit_note", "sub_questions", "queries"],
    "properties": {
        "in_scope": {"type": "boolean"},
        "scope_note": {"type": "string"},
        "public_sources": {"type": "string", "enum": ["answerable", "not_answerable"]},
        "limit_note": {"type": "string"},
        "sub_questions": {"type": "array", "items": {"type": "string"}},
        "queries": {"type": "array", "items": {"type": "string"}},
    },
}
CLAIMS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["claims"],
    "properties": {"claims": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["text", "quote", "status", "published"],
        "properties": {
            "text": {"type": "string"},
            "quote": {"type": "string"},
            "status": {"type": "string", "enum": ["final_rule", "proposed_rule", "guidance", "law",
                                                   "estimate", "commentary", "other"]},
            "published": {"type": "string"},
        }}}},
}
SUPPORT_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["checks"],
    "properties": {"checks": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["id", "support", "confidence", "reason", "narrowed_claim"],
        "properties": {
            "id": {"type": "string"},
            "support": {"type": "string", "enum": ["supported", "partial", "unsupported"]},
            "confidence": {"type": "number"},
            "reason": {"type": "string"},
            "narrowed_claim": {"type": "string"},
        }}}},
}
CONFLICT_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["pair_rulings", "conflicts"],
    "properties": {"pair_rulings": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["a", "b", "quantity", "verdict", "explanation"],
        "properties": {
            "a": {"type": "string"}, "b": {"type": "string"},
            "quantity": {"type": "string"},
            "verdict": {"type": "string", "enum": ["conflict", "same_value", "different_topic"]},
            "explanation": {"type": "string"},
        }}},
                   "conflicts": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["claim_ids", "topic", "explanation", "governing_claim_id", "why_governs"],
        "properties": {
            "claim_ids": {"type": "array", "items": {"type": "string"}},
            "topic": {"type": "string"},
            "explanation": {"type": "string"},
            "governing_claim_id": {"type": "string"},
            "why_governs": {"type": "string"},
        }}}},
}
BRIEF_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["briefing_md", "used_claim_ids"],
    "properties": {"briefing_md": {"type": "string"},
                   "used_claim_ids": {"type": "array", "items": {"type": "string"}}},
}

PLAN_SYS = """You plan research for the Strategy team of Meridian Health Partners (a fictional nonprofit hospital
network in South Texas). The message gives today's date, the query limit, and the question.
Scope gate: almost every question is in scope. Scout researches public healthcare policy, regulation, payment
rules, drug pricing programs (such as 340B), compliance requirements, and market facts, including their effect on
MHP. Set in_scope=false when the question asks for a clinical decision: which diagnosis, treatment, drug, dose,
or switch is right for a patient or group of patients (for example "should our AFib patients move from warfarin
to apixaban?", "what dose should we use?", "which test should we order?"). That stays out of scope even when the
question also mentions prices, coverage, guidelines, or a policy change; do not rewrite it into a policy question.
Also set in_scope=false when it is plainly unrelated to healthcare policy or business. Otherwise, and when unsure
whether a policy question is in scope, set in_scope=true.
Public sources: set public_sources="not_answerable" when the core answer cannot exist in public sources, because
the question needs MHP's own internal data (its savings, revenue, volumes, contracts, staffing), or asks about a
rule, report or payment year that has not been published yet as of today (CMS usually proposes a calendar-year
payment rule around July of the year before and finalizes it around November). Then give a one-sentence
limit_note saying what cannot be verified and why, and still plan searches for useful public background.
Otherwise set public_sources="answerable" and limit_note "".
If in_scope=false, give a one-line scope_note and empty lists; otherwise scope_note is "". Split the question into 3-6 sub-questions (what changed, effective
dates, who is affected, dollar impact, proposed vs final, what is pending). Then write web search queries, no more than the query limit:
one per sub-question, plus a second, differently worded query for the most important ones. Write each query
the way the official document or news headline would phrase it, starting with the program's full official
name and adding its acronym (e.g. "hospital outpatient prospective payment system OPPS calendar year 2027 final
rule CMS fact sheet"); write "calendar year 2027", never "CY 2027". Do not use site: or other search operators
(the search engines here ignore them); instead name the publisher in plain words (CMS fact sheet, Federal
Register, HRSA, AAMC). Do not start a query with a single common word such as calendar, hospital, physician,
Medicare or association; start with the most distinctive multi-word name. Include one or two queries likely to
surface trade press or research coverage (name outlets such as Fierce Healthcare or Becker's), so disagreements
between sources can be found."""

EXTRACT_SYS = """You extract factual claims from ONE web page for a policy research briefing.
Rules:
- Only use the page text provided. Never add outside knowledge.
- First pick the "quote": copied EXACTLY, character for character, from the page text, one continuous span of
  10-60 words. Do not stitch spans together, fix typos, or add ellipses.
- Then write the claim "text" FROM THE QUOTE ONLY: one sentence a reader could check against the quote alone.
  Every number, percentage, dollar amount, year, date, rule name, law name, program name and status word in the
  claim must appear in the quote itself. If the page states a detail elsewhere (for example the year in a heading),
  either choose a longer quote that contains it, or leave the detail out of the claim text.
- Prefer quotes that state a number, date, or rule status for the question's topic.
- "status": final_rule, proposed_rule, guidance, law, estimate (projections/modeled impacts), commentary, or other.
  This describes the source, and may come from the rest of the page.
- "published": the publication or effective date the page states for this item, or "" if none is stated.
  This may also come from the rest of the page. Neither field may be written into the claim text unless the quote says it.
- Return at most {k} claims, most decision-relevant first. Return an empty list if nothing is relevant."""

SUPPORT_SYS = """You are a strict citation checker. For each item you get a CLAIM and the QUOTE cited for it.
Judge only from the quote. Ignore anything you know from elsewhere, including what the source page is about.
- supported: a reader seeing only this quote would agree with every part of the claim:
  every number, year and date, and which year or period each figure belongs to;
  every named organization, program, law, provision, or report (a claim naming "the imaging provision" or
  "the Robert Graham Center" when the quote says "this provision" or cites a footnote is NOT supported);
  the rule status (a claim saying "final" or "finalized" needs the quote to say so);
  every descriptive phrase, purpose, or cause (e.g. "to control unnecessary volume increases") and scope
  (exceptions in the quote, such as excluded drugs, must not be dropped).
- partial: the quote backs the core of the claim, but the claim adds or changes any detail above.
- unsupported: the quote does not back the claim, or ties a figure to a different year or entity.
confidence: 0 to 1, how sure you are of your label. reason: one short sentence naming what is missing, if anything.
narrowed_claim: if partial, rewrite the claim using only what the quote says, staying close to the quote's own
words (drop the extra details; never add any). If supported, repeat the claim unchanged. If unsupported, return ""."""

CONFLICT_SYS = """You find disagreements between verified claims, each with its exact quote and source.
A disagreement is any case where two claims give DIFFERENT values for the same thing, or for two measures of the
same thing: a rate or percentage, a dollar amount, a date or year, a rule's status (proposed vs final), or who or
what is covered. Report it even when the difference has an innocent explanation (proposed vs final rule, different
year, different measure such as a statutory update of +0.25% vs a net change of -2.31% in the same conversion
factor): the reader must see both sides.
Step 1, pair_rulings: rule on EVERY pair in the CANDIDATE PAIRS list, in the order given, one entry each (a, b as
listed). quantity: what each claim measures, in a few words. verdict:
- conflict: a reader could take both claims as answers to the same factual question (same program or rule,
  same provider group, same period, or the same item in its proposed and final form), and they give different
  values, or two measures of the same quantity that differ; or the final rule changed what was proposed
  (different method, scope or value);
- same_value: they state the same value, possibly in different words or units, including a final rule that
  kept the proposal unchanged ("proposing to exempt X" and "exempting X");
- different_topic: they measure different things: different program, provider group or service; different
  laws, bills or awards (slots made available by one law vs slots a pending bill would add vs slots awarded in
  one round); spending or estimates for different years that no claim presents as the same period.
Step 2, conflicts: list each disputed quantity once, with all claim ids that give a value for it, covering the
pairs ruled conflict in step 1 and the pairs ALREADY FLAGGED BY SCOUT'S RULES; one entry per quantity. For each give: a short topic, a plain explanation of
the likely reason (proposed vs final, different year, different scope, different measure, or unexplained), the
governing claim id, and why it governs (official final rule text > fact sheet > research > trade press > vendor;
final > proposed; newer > older). Return an empty list only if there are none."""

BRIEF_SYS = """You write a one-page briefing for the VP of Strategy of Meridian Health Partners (fictional client).
Use ONLY the verified claims given. Cite every factual sentence with claim ids in square brackets, e.g. [C3] or
[C3][C7]. Never state a number, date, or rule status that is not in a cited claim. Label proposed vs final, and
label estimates as estimates. Expand acronyms on first use. Plain words, short sentences, no hedging stacks, no
recommendations unless asked. Impact on MHP may use only the client facts given, and must say so when the
dollar impact cannot be computed from the sources.
Use exactly these Markdown sections:
## Bottom line   (exactly 3 one-sentence bullets, most important first, each cited)
## What changed
## What it means for MHP
## Where sources disagree   (for each conflict: two lines max, name the governing source and why; or "No material disagreements found.")
## Could not verify   (list what was dropped and why, from the list given; or "Nothing was dropped.")
If a PUBLIC-SOURCE LIMIT is given: the first Bottom line bullet says plainly that the question cannot be answered
from public sources and why (no citation needed for that bullet). Present every claim only as background, with the
year and rule it comes from; never say or suggest that a claim answers the question, applies to the year asked
about, or describes MHP's own figures.
Do not write a Sources section or a disclaimer; they are added automatically.
Also return used_claim_ids: every claim id you cited."""


def _client_facts() -> str:
    f = SHARED_DIR / "CLIENT-BRIEF.md"
    try:
        text = f.read_text(encoding="utf-8")
        m = re.search(r"## 2\..*?(?=\n## 3\.)", text, re.S)
        return m.group(0) if m else text[:2000]
    except OSError:
        return "Meridian Health Partners: fictional nonprofit hospital network in South Texas with imaging clinics."


class SearchUnavailable(Exception):
    pass



# Years that name a law ("Bipartisan Budget Act of 2015", "Consolidated Appropriations Act, 2026", "BBA 2015")
# say nothing about which payment year a claim is about, so the year check ignores them.
_LAW_YEAR = re.compile(r"\b(?:Act|Acts)\s*(?:of|,)?\s*(20\d\d)\b|\b(?:BBA|CAA|ACA|IRA|MACRA|OBBBA)\s*(?:of\s*)?(20\d\d)\b")


def _topic_years(text: str) -> set[str]:
    return years(_LAW_YEAR.sub(" ", text or ""))

class Research:
    def __init__(self, question: str, case_id: str = "demo", log=print, model: str | None = None):
        self.q = question.strip()
        self.m_main = mhp_llm.resolve(model or ROLE_MAIN)   # full "endpoint:model" ref
        self.m_fast = mhp_llm.resolve(ROLE_FAST)
        # Support check: a separate, stronger model when credentials allow (SCOUT_CHECK_MODEL overrides).
        chk = os.environ.get("SCOUT_CHECK_MODEL") or "judge"
        self.m_check = mhp_llm.resolve(chk) if mhp_llm.has_credentials(chk) else self.m_main
        self.search_provider = minweb.PROVIDER if minweb.active() else mhp_search.provider()
        # SearXNG returns one merged page of about 20-40 results for the same single request, so reading 30 costs
        # the upstream engines nothing extra. Run 2026-12-12-05 showed why it matters: the engines that match only
        # a query's first word (calendar, physician, Medicare) fill the top 8 with calendar, dictionary and home
        # pages, and the relevant pages from the better engine sit below them. Paid providers keep 8.
        self.per_query = 30 if self.search_provider in ("searxng", minweb.PROVIDER) else 8
        self.q_years = years(question)
        self.case_id = case_id
        self.log = log
        self.lim = limits()
        self.meter = CostMeter(cap_usd=self.lim.usd_per_question)
        self.fetcher = Fetcher(log=log)
        self.t0 = time.monotonic()
        self.today = datetime.now(timezone.utc).date().isoformat()
        self.skipped: list[dict] = []
        self.unverified: list[dict] = []
        self.status = "ok"
        self.stop_note = ""
        self.search_stats = {"live": 0, "cached": 0, "empty": 0, "failed": 0}
        self.public_sources = "answerable"
        self.limit_note = ""

    def elapsed(self) -> float:
        return time.monotonic() - self.t0

    # ---------------- steps ----------------
    def plan(self) -> dict:
        self.log("Planning sub-questions and searches")
        self.meter.check(estimate(self.m_fast, 1500, 4000), "plan")
        p = searchcache.get_plan(self.q, PLAN_SYS, self.m_fast)
        if p is not None:
            self.log("  reusing this question's saved plan (cache/plans, 24 h), so reruns send the same searches")
        else:
            p = self._plan_call()
            searchcache.put_plan(self.q, PLAN_SYS, self.m_fast, p)
        if not p.get("in_scope", True):
            self.log(f"  out of scope: {p.get('scope_note', '')}")
            return p
        p["queries"] = [q for q in p["queries"] if q.strip()][: min(self.lim.max_searches, 8)]
        for s in p["sub_questions"]:
            self.log(f"  sub-question: {s}")
        return p

    def _plan_call(self) -> dict:
        return llm.json_call(self.meter, "plan", self.m_fast,
                          PLAN_SYS,
                          f"Today: {self.today}\nQuery limit: {min(self.lim.max_searches, 8)}\nQuestion: {self.q}", PLAN_SCHEMA, max_tokens=8000, effort="low")

    def _run_search(self, q: str):
        """One search: the frozen corpus's stand-in in grading mode, else mhp_search (searxng | brave | tavily)."""
        if self.search_provider == minweb.PROVIDER:
            hits = [mhp_search.Hit(u, t, s, n) for n, (u, t, s) in enumerate(minweb.corpus().search(q, self.per_query), 1)]
            return mhp_search.SearchResult(minweb.PROVIDER, q, hits, 0.0, 0)
        return mhp_search.search(q, count=self.per_query)

    def search(self, queries: list[str], sub_questions: list[str] | None = None) -> list[dict]:
        """Scout's code runs each query through mhp_search (searxng | brave | tavily).
        Snippets are never cited; every page is fetched and read by Scout itself.
        Gentle on the search service: cached results are reused (cache/search, 24 h), searching stops once
        there are enough results, the gap between live queries grows after an empty answer, and searching
        stops after 3 empty or failed answers in a row."""
        self.log(f"Searching the web with {self.search_provider} ({len(queries)} queries)")
        per_search = mhp_search.PRICE_PER_SEARCH.get(self.search_provider, 0.0)
        by_url: dict[str, dict] = {}
        nq = max(1, len(queries))
        enough = self.lim.max_pages * 2          # relevant, non-junk results: plenty to choose 10 pages from
        gap = 2.0 if self.search_provider == "searxng" else 0.0
        empty_streak, live = 0, 0
        queries = [ranking.expand_query(q) for q in queries]
        rel = ranking.Relevance(self.q, sub_questions or [])
        useful = lambda: sum(1 for r in by_url.values() if not ranking.junk_reason(r["url"], r["title"])
                             and rel.score(r["url"], r["title"]) >= ranking.GOOD)
        for qi, q in enumerate(queries):
            if qi and useful() >= enough:
                self.log(f"  enough relevant results; {len(queries) - qi} queries not needed")
                break
            hits = (None if self.search_provider == minweb.PROVIDER else searchcache.get(self.search_provider, q, self.per_query))
            if hits is not None:
                self.search_stats["cached"] += 1
            else:
                try:
                    self.meter.check(per_search, "search")
                except BudgetExceeded:
                    self.skipped.append({"url": "", "reason": f"cost limit: query not run: {q}"})
                    break
                if live and gap:
                    time.sleep(gap)
                live += 1
                try:
                    res = self._run_search(q)
                    self.meter.record_search(res.provider, res.cost_usd)
                    hits = res.hits
                except mhp_search.SearchError as e:
                    self.search_stats["failed"] += 1
                    self.skipped.append({"url": "", "reason": f"search failed ({e}): {q}"})
                    self.log(f"  search failed: {e}")
                    hits = []
                if hits:
                    self.search_stats["live"] += 1
                    searchcache.put(self.search_provider, q, hits, self.per_query)
                    empty_streak, gap = 0, (2.0 if self.search_provider == "searxng" else 0.0)
                else:
                    self.search_stats["empty"] += 1
                    empty_streak += 1
                    self.log(f"  search returned 0 results: {q}")
                    if empty_streak >= 3:
                        self.log("  3 empty search answers in a row: the search service looks rate-limited "
                                 "or down; stopping searches for this question")
                        break
                    gap = max(gap, 2.0) * 2          # back off: 4 s, 8 s
            for h in hits:
                order = (h.rank - 1) * nq + qi          # interleave: every query's top hits come first
                key = ranking.canonical_url(h.url)      # same page with ?utm=/?trk= counts once
                if key not in by_url or order < by_url[key]["order"]:
                    by_url[key] = {"url": h.url, "title": h.title, "order": order}
        if empty_streak < 3 and useful() < 4:
            extra = [q for q in ranking.fallback_queries(self.q, self.q_years) if q not in queries]
            extra = extra[: max(0, self.lim.max_searches - len(queries))]
            if extra:
                self.log(f"  only {useful()} relevant results; trying {len(extra)} code-built queries")
            for q in extra:
                hits = (None if self.search_provider == minweb.PROVIDER else searchcache.get(self.search_provider, q, self.per_query))
                if hits is None:
                    try:
                        self.meter.check(per_search, "search")
                        if gap:
                            time.sleep(gap)
                        res = self._run_search(q)
                        self.meter.record_search(res.provider, res.cost_usd)
                        hits = res.hits
                        searchcache.put(self.search_provider, q, hits, self.per_query)
                        self.search_stats["live" if hits else "empty"] += 1
                    except (mhp_search.SearchError, BudgetExceeded) as e:
                        self.search_stats["failed"] += 1
                        self.log(f"  search failed: {e}")
                        hits = []
                else:
                    self.search_stats["cached"] += 1
                for h in hits:
                    order = (h.rank - 1) * nq + nq       # after every planned query's hits
                    key = ranking.canonical_url(h.url)
                    if key not in by_url:
                        by_url[key] = {"url": h.url, "title": h.title, "order": order}
        results = sorted(by_url.values(), key=lambda r: r["order"])
        for r in results:
            r["tier"] = tier_for(r["url"])
        s = self.search_stats
        self.log(f"  {len(results)} unique results ({s['live']} live, {s['cached']} from cache, "
                 f"{s['empty']} empty, {s['failed']} failed)")
        return results

    def choose(self, results: list[dict], sub_questions: list[str]) -> list[dict]:
        """Drop junk (videos, dictionaries, home and sign-in pages), score the rest by how well title and
        address match the question (official sources get extra points), then take the best within the page
        limit and at most 4 pages per site. A few lower-tier pages stay so disagreements can surface."""
        rel = ranking.Relevance(self.q, sub_questions)
        good, weak = [], []
        for r in results:
            why = ranking.junk_reason(r["url"], r.get("title", ""))
            if why:
                self.skipped.append({"url": r["url"], "reason": why})
                continue
            r["relevance"] = rel.score(r["url"], r.get("title", ""))
            r["points"] = r["relevance"] + ranking.TIER_POINTS[r["tier"]]
            (good if r["relevance"] >= ranking.GOOD else weak).append(r)
        n = self.lim.max_pages if self.public_sources == "answerable" else min(self.lim.max_pages, 5)
        if len(good) < n:                       # fill the page slots with the best loosely matching pages
            fill = sorted((r for r in weak if r["relevance"] >= 1), key=lambda r: (-r["points"], r["order"]))
            good += fill[: n - len(good)]
        for r in weak:
            if r not in good:
                self.skipped.append({"url": r["url"], "reason": "not relevant to the question (title and address)"})
        ranked = sorted(good, key=lambda r: (-r["points"], r["order"]))
        out, self.spares = [], []
        for r in ranked:
            (out if len(out) < n else self.spares).append(r)
        self.page_target = n
        if out:
            self.log("  reading order: " + "; ".join(f"{host_of(r['url'])} (T{r['tier']}, {r['relevance']})"
                                                     for r in out[:6]))
        return out

    THIN_PAGE = 600      # characters; pages built by JavaScript come back as a title and a menu

    def read(self, chosen: list[dict]) -> list:
        """Read the chosen pages. A page that fails, has almost no text, or is the 5th from one site is
        replaced by the next-best spare result, so answerable questions still get their full page count."""
        pages, per_host, seen = [], {}, set()
        queue = list(chosen)
        spares = list(getattr(self, "spares", []))
        target = getattr(self, "page_target", len(chosen))
        while queue or (spares and len(pages) < target):
            r = queue.pop(0) if queue else spares.pop(0)
            h = host_of(r["url"])
            if len(pages) >= target or per_host.get(h, 0) >= 4:
                self.skipped.append({"url": r["url"], "reason": "over page limit"})
                continue
            if len(pages) >= 8 and self.elapsed() > self.lim.seconds_target:
                self.skipped.append({"url": r["url"], "reason": "time limit"})
                continue
            self.log(f"Reading {h} (Tier {r['tier']})")
            pg = self.fetcher.fetch(r["url"], use_cache=False)     # fetched live in this run
            if not pg.ok:
                self.skipped.append({"url": r["url"], "reason": pg.note or f"HTTP {pg.status}"})
                self.log(f"  skipped: {pg.note or pg.status}")
                continue
            if len((pg.text or "").strip()) < self.THIN_PAGE:
                self.skipped.append({"url": r["url"], "reason": "page has almost no text (likely built by JavaScript)"})
                self.log("  skipped: almost no text")
                continue
            if pg.text_sha256 in seen:
                self.skipped.append({"url": r["url"], "reason": "same text as a page already read"})
                continue
            seen.add(pg.text_sha256)
            pg.title = pg.title if pg.title and pg.title != pg.url else (r.get("title") or pg.url)
            per_host[h] = per_host.get(h, 0) + 1
            pages.append(pg)
        for r in spares:
            self.skipped.append({"url": r["url"], "reason": "over page limit"})
        return pages

    def extract(self, pages, sub_questions) -> list[dict]:
        terms = keywords(self.q, *sub_questions)
        fixed = f"Question: {self.q}\nSub-questions:\n- " + "\n- ".join(sub_questions)   # same for every page
        claims = []
        for pg in pages:
            passages = top_passages(pg.text, terms)
            body = "\n\n".join(p for _, p in passages)
            est = estimate(self.m_main, len(body) // 3 + 800, 4000)
            # keep money back for checking, conflicts and the briefing
            if self.meter.would_exceed(est + 0.12):
                self.skipped.append({"url": pg.url, "reason": "cost limit before extraction"})
                self.log(f"  cost limit: not extracting {host_of(pg.url)}")
                continue
            self.log(f"Extracting claims from {host_of(pg.url)}")
            user = f"Page title: {pg.title}\nURL: {pg.final_url}\n\nPAGE TEXT:\n{body}"
            out = llm.json_call(self.meter, "extract", self.m_main, EXTRACT_SYS.format(k=6), user,
                                CLAIMS_SCHEMA, max_tokens=12000, effort="low", context=fixed)
            for c in out["claims"]:
                c["page"] = pg
                claims.append(c)
        for i, c in enumerate(claims, start=1):
            c["id"] = f"C{i}"
        self.log(f"  {len(claims)} candidate claims")
        return claims

    def verify_quotes(self, claims: list[dict]) -> list[dict]:
        """Quote must be on the page we read, and still on the page when fetched again now."""
        kept = []
        for c in claims:
            if len(c["quote"].split()) > 65 or not quote_in_block(c["quote"], c["page"].text):
                self._unverify(c, "quoted text not found word for word within one paragraph of the page")
            elif not quote_in_raw(c["quote"], c["page"].raw_text):
                self._unverify(c, "quote not found in the page's plain visible text (extractor joined or changed text)")
            elif self._wrong_year(c):
                self._unverify(c, f"source is about {', '.join(sorted(self._src_years(c)))} and never names "
                                  f"{', '.join(sorted(self.q_years))}, the year the question asks about"
                                  if not (_topic_years(c["quote"]) | _topic_years(c["text"])) else
                                  f"source is about {', '.join(sorted(self._src_years(c)))}; "
                                  f"the question asks about {', '.join(sorted(self.q_years))}")
            else:
                kept.append(c)
        urls = sorted({c["page"].url for c in kept})
        self.log(f"Re-fetching {len(urls)} cited pages to confirm quotes")
        live = {u: self.fetcher.fetch(u, use_cache=False, save=False) for u in urls}
        final = []
        for c in kept:
            lp = live[c["page"].url]
            if not lp.ok:
                self._unverify(c, f"page did not load on re-fetch ({lp.note or lp.status})")
            elif not quote_in_block(c["quote"], lp.text) or not quote_in_raw(c["quote"], lp.raw_text):
                self._unverify(c, "quote no longer on the live page (page changed)")
            else:
                c["drift"] = lp.text_sha256 != c["page"].text_sha256
                # cite the page's own characters (curly quotes, dashes), not the model's retyped version
                span = exact_span(c["quote"], c["page"].text) or exact_span(c["quote"], c["page"].raw_text)
                if span:
                    c["quote"] = re.sub(r"\s+", " ", span).strip()
                final.append(c)
        self.log(f"  {len(final)} of {len(claims)} quotes confirmed on the live page")
        return final

    def _support_call(self, claims: list[dict], step: str) -> dict:
        items = "\n\n".join(f"id: {c['id']}\nCLAIM: {c['text']}\nQUOTE: \"{c['quote']}\"" for c in claims)
        self.meter.check(estimate(self.m_check, len(items) // 3 + 600, 120 * len(claims) + 3000), step)
        out = llm.json_call(self.meter, step, self.m_check, SUPPORT_SYS, items, SUPPORT_SCHEMA,
                            max_tokens=16000, effort="medium")
        return {x["id"]: x for x in out["checks"]}

    @staticmethod
    def _numbers_ok(text: str, quote: str, title: str = "") -> bool:
        """Every number/year/percent in the claim must be in the quote, and every acronym or coded name
        (OPPS, 340B) must be in the quote or the page title (local, deterministic)."""
        squash = lambda x: x.replace(" ", "").replace(".", "")
        allowed = squash(quote + " " + title)
        terms = {t for t in key_terms(text) if t not in {"CY", "FY", "US"}}
        if not (numbers(text) <= numbers(quote) and all(squash(t) in allowed for t in terms)):
            return False
        caps, other = uncovered_words(text, quote, title)
        return not caps and not other

    @staticmethod
    def _fall_back_to_quote(c: dict) -> None:
        """A claim that could not be narrowed to something its quote fully backs is restated as the quote
        itself, attributed to the source. Nothing is lost from the briefing, and nothing is overstated."""
        c.setdefault("original_text", c["text"])
        c["text"] = f'The source states: "{c["quote"].strip()}"'
        c["support"] = "supported"
        c["support_reason"] = "claim restated as the source's own words"

    def _src_years(self, c: dict) -> set[str]:
        """Years the claim is about: from its quote and text. When the quote names no year:
        - questions public sources can't answer (e.g. a rule not yet published) fall back to the page title's years;
        - otherwise the page counts as off-year only if its whole text, title and address never name the
          question's year; then its own years (title, address, stated date, else the top of the page) are used.
          A 2018 article about the CY 2019 rule is caught; a 2026 article about the CY 2027 rule is not, because it
          names 2027 somewhere (title years alone dropped good claims in run 06)."""
        ys = _topic_years(c["quote"]) | _topic_years(c["text"])
        if ys or not self.q_years:
            return ys
        pg = c["page"]
        if self.public_sources == "not_answerable":
            return years(pg.title)
        whole = " ".join([pg.title or "", pg.url or "", getattr(pg, "final_url", "") or "", pg.text or "",
                          pg.raw_text or ""])
        if years(whole) & self.q_years:
            return set()
        own = years(" ".join([pg.title or "", pg.url or "", c.get("published", "") or ""]))
        return own or years((pg.text or "")[:3000])

    def _wrong_year(self, c: dict) -> bool:
        """The question names a year, and this claim's quote (or, for a yearless quote, its page) names only other years."""
        if not self.q_years:
            return False
        ys = self._src_years(c)
        return bool(ys) and not (ys & self.q_years)

    def check_support(self, claims: list[dict]) -> list[dict]:
        """Separate model call judges each claim against its quote alone. Claims that say more than the
        quote are narrowed to what the quote supports, then checked again. A claim is 'supported' only if
        the checker says so AND every number in it appears in the quote."""
        if not claims:
            return []
        self.log(f"Checking support for {len(claims)} claims (separate model call)")
        by_id = self._support_call(claims, "support")
        kept, retry = [], []
        for c in claims:
            chk = by_id.get(c["id"])
            if not chk:
                self._unverify(c, "support check returned no verdict")
                continue
            sup = chk["support"]
            if sup == "supported" and not self._numbers_ok(c["text"], c["quote"], c["page"].title):
                sup = "partial"
            c.update(support=sup, confidence=round(max(0.0, min(1.0, float(chk["confidence"]))), 2),
                     support_reason=chk["reason"])
            if sup == "unsupported":
                self._unverify(c, f"quote does not support the claim: {chk['reason']}")
            elif sup == "partial":
                narrowed = (chk.get("narrowed_claim") or "").strip()
                if len(narrowed.split()) >= 4 and narrowed != c["text"] and self._numbers_ok(narrowed, c["quote"], c["page"].title):
                    c["original_text"], c["text"] = c["text"], narrowed
                    retry.append(c)
                else:
                    self._fall_back_to_quote(c)
                    kept.append(c)
            else:
                kept.append(c)
        if retry:
            self.log(f"  narrowed {len(retry)} claims to what their quotes say; re-checking")
            try:
                by_id2 = self._support_call(retry, "support_recheck")
            except BudgetExceeded:
                by_id2 = {}
            for c in retry:
                chk = by_id2.get(c["id"])
                if chk and chk["support"] == "supported" and self._numbers_ok(c["text"], c["quote"], c["page"].title):
                    c.update(support="supported", confidence=round(max(0.0, min(1.0, float(chk["confidence"]))), 2),
                             support_reason=chk["reason"])
                    kept.append(c)
                    continue
                if chk and chk["support"] == "unsupported":
                    self._unverify(c, f"quote does not support the narrowed claim: {chk['reason']}")
                    continue
                self._fall_back_to_quote(c)
                kept.append(c)
        n_sup = sum(1 for c in kept if c["support"] == "supported")
        n_q = sum(1 for c in kept if c.get("support_reason") == "claim restated as the source's own words")
        self.log(f"  {n_sup} supported ({n_q} restated as the source's own words), {len(kept) - n_sup} partial")
        return kept

    def find_conflicts(self, claims: list[dict]) -> list[dict]:
        """Same evidence, same conflicts:
        1. code rules flag clear disagreements (different values for the same measure in the same unit from two
           sources; proposed vs finalized for the same policy) with no model involved;
        2. the remaining candidate pairs are ruled by the model one by one; each ruling is saved under the two
           quotes and pages (cache/conflicts), so a rerun reuses it;
        3. the model's own conflict list is used only for wording (topic, explanation, governing source) of
           groups found in steps 1-2, never to add or drop a conflict."""
        if len(claims) < 2:
            return []
        self.log("Looking for disagreements between sources")
        by_id = {c["id"]: c for c in claims}
        pairs = conflicts_mod.candidate_pairs(claims)
        code_hits, code_measure = {}, {}
        for c1, c2 in [(x, y) for i, x in enumerate(claims) for y in claims[i + 1:]]:
            hit = conflicts_mod.code_rule(c1, c2)
            if hit:
                code_hits[(c1["id"], c2["id"])] = hit[1]
                code_measure[(c1["id"], c2["id"])] = hit[0]
        rulings, ask = {}, []
        for a, b in pairs:
            if (a, b) in code_hits:
                continue
            saved = conflicts_mod.get_ruling(by_id[a], by_id[b], CONFLICT_SYS)
            if saved:
                rulings[(a, b)] = saved
            else:
                ask.append((a, b))
        out = {"pair_rulings": [], "conflicts": []}
        if ask or code_hits:
            items = "\n".join(f"{c['id']} | Tier {c['page'].tier} | {host_of(c['page'].url)} | {c['status']} | "
                              f"published {c['published'] or 'n/a'} | CLAIM: {c['text']} | QUOTE: \"{c['quote']}\""
                              for c in claims)
            items += "\n\nCANDIDATE PAIRS (rule on each):\n" + (
                "\n".join(f"{a} vs {b}: \"{by_id[a]['text']}\" / \"{by_id[b]['text']}\"" for a, b in ask)
                or "(none: list only the conflicts below)")
            if code_hits:
                items += "\n\nALREADY FLAGGED BY SCOUT'S RULES (include them in conflicts, explain each):\n" + \
                    "\n".join(f"{a} vs {b}: {why}" for (a, b), why in code_hits.items())
            self.meter.check(estimate(self.m_main, len(items) // 3 + 600, 4000), "conflicts")
            try:
                out = llm.json_call(self.meter, "conflicts", self.m_main, CONFLICT_SYS, items, CONFLICT_SCHEMA,
                                    max_tokens=12000, effort="medium")
            except llm.BadModelOutput:
                out = {"pair_rulings": [], "conflicts": []}
                self.log("  conflict step: model output unusable; using Scout's rules only")
        asked = set(ask)
        for r in out.get("pair_rulings", []):
            a, b = r.get("a", "").strip(), r.get("b", "").strip()
            key = (a, b) if (a, b) in asked else (b, a) if (b, a) in asked else None
            if key and r.get("verdict") in ("conflict", "same_value", "different_topic"):
                rulings[key] = r
                conflicts_mod.put_ruling(by_id[key[0]], by_id[key[1]], CONFLICT_SYS, r)
        hit_pairs = list(code_hits) + [k for k, r in rulings.items() if r.get("verdict") == "conflict"]
        model_groups = [x for x in out.get("conflicts", []) if isinstance(x, dict)]
        # pairs that share a claim form one group, so one disputed quantity is reported once
        member_sets = conflicts_mod.groups(hit_pairs)
        conflicts = []
        for members in member_sets:
            gid = f"G{len(conflicts) + 1}"
            mset = set(members)
            best = max(model_groups, key=lambda x: len(mset & set(x.get("claim_ids", []))), default=None)
            if best and len(mset & set(best.get("claim_ids", []))) >= 2:
                topic, expl = best.get("topic", ""), best.get("explanation", "")
                gov = best.get("governing_claim_id") if best.get("governing_claim_id") in mset else None
                why_gov = best.get("why_governs", "") if gov else ""
            else:
                r = next((rulings[p] for p in hit_pairs if p in rulings and set(p) <= mset), None)
                m = next((code_measure[p] for p in code_measure if set(p) <= mset), "")
                if r:
                    topic, expl = r.get("quantity", ""), r.get("explanation", "")
                elif m == "rule status":
                    topic, expl = "proposed vs final", "One source describes the policy as proposed, the other as finalized; check what changed."
                else:
                    figs = []
                    for cid in members:
                        vals = conflicts_mod.measured(by_id[cid]["text"] + " " + by_id[cid]["quote"]).get(m, {})
                        figs.append(f"{cid}: " + ", ".join(sorted(set().union(*vals.values()))) if vals else cid)
                    topic = m
                    expl = (f"Sources give different {m} figures ({'; '.join(figs)}). They differ in year, "
                            "scope or method as their claims state; the sources do not reconcile them.")
                gov = None
            if not gov:
                gov = self._governing(*[by_id[m] for m in members])["id"]
                why_gov = "official source, final over proposed, newer over older (rule applied by Scout)"
            for m in members:
                by_id[m]["conflict_group"] = gid
            conflicts.append({"group": gid, "claim_ids": members, "topic": topic, "explanation": expl,
                              "governing_claim_id": gov, "why_governs": why_gov})
        n_saved = sum(1 for p in rulings if p not in asked)
        self.log(f"  {len(conflicts)} disagreement(s) flagged ({len(code_hits)} pair(s) by rule, "
                 f"{len(asked)} sent for a ruling, {n_saved} rulings reused)")
        return conflicts

    @staticmethod
    def _governing(*cs: dict) -> dict:
        """Source order for conflicts Scout adds itself: higher tier, then final over proposed, then newer."""
        rank = {"final_rule": 0, "law": 0, "guidance": 1, "proposed_rule": 2}
        def key(c):
            ys = years(c.get("published") or "")
            return (c["page"].tier, rank.get(c["status"], 3), -int(max(ys)) if ys else 0)
        return min(cs, key=key)

    def write_briefing(self, claims, conflicts) -> str:
        self.log("Writing the briefing")
        lines = [f"{c['id']} | {TIER_LABEL[c['page'].tier]} | {c['status']} | published {c['published'] or 'n/a'} | "
                 f"support {c['support']} | {c['text']} | source: {c['page'].title}" for c in claims]
        conf = [f"{x['group']}: {x['topic']} | claims {', '.join(x['claim_ids'])} | {x['explanation']} | "
                f"governs: {x['governing_claim_id']} because {x['why_governs']}" for x in conflicts]
        dropped = [f"- {u['text']} ({u['reason']})" for u in self.unverified]
        reasons: dict[str, int] = {}
        for k in self.skipped:
            reasons[k["reason"].split(":")[0]] = reasons.get(k["reason"].split(":")[0], 0) + 1
        if reasons:
            dropped.append("- Sources not used: " + "; ".join(f"{n} × {r}" for r, n in reasons.items()))
        dropped = dropped or ["(none)"]
        limit = f"PUBLIC-SOURCE LIMIT: {self.limit_note}\n\n" if self.limit_note else ""
        user = (f"Question: {self.q}\nToday: {self.today}\n\n{limit}CLIENT FACTS (fictional):\n{_client_facts()}\n\n"
                "VERIFIED CLAIMS:\n" + ("\n".join(lines) or "(none)") +
                "\n\nCONFLICTS:\n" + ("\n".join(conf) or "(none)") +
                "\n\nCOULD NOT VERIFY:\n" + "\n".join(dropped))
        self.meter.check(estimate(self.m_main, len(user) // 3 + 800, 7000), "briefing")
        out = llm.json_call(self.meter, "briefing", self.m_main, BRIEF_SYS, user, BRIEF_SCHEMA,
                            max_tokens=16000, effort="medium")
        md = out["briefing_md"]
        valid = {c["id"] for c in claims}
        # remove any citation marker that does not point at a verified claim
        md = re.sub(r"\[(C\d+)\]", lambda m: m.group(0) if m.group(1) in valid else "", md)
        return md

    # ---------------- assembly ----------------
    def _unverify(self, c: dict, reason: str) -> None:
        self.unverified.append({"text": c["text"], "url": c["page"].url, "quote": c["quote"], "reason": reason})

    def _sources_md(self, claims) -> str:
        by_url: dict[str, dict] = {}
        for c in claims:
            e = by_url.setdefault(c["page"].final_url, {"tier": c["page"].tier, "title": c["page"].title, "ids": []})
            e["ids"].append(c["id"])
        out = ["## Sources"]
        for tier in (1, 2, 3, 4):
            rows = [(u, e) for u, e in by_url.items() if e["tier"] == tier]
            if not rows:
                continue
            out.append(f"\n**{TIER_LABEL[tier]}**\n")
            for u, e in rows:
                out.append(f"- {e['title']} — <{u}> (supports {', '.join(e['ids'])}; accessed {self.today})")
        return "\n".join(out)

    def run(self) -> dict:
        claims, conflicts, briefing, sub_qs = [], [], "", []
        try:
            plan = self.plan()
            sub_qs = plan["sub_questions"]
            if plan.get("public_sources") == "not_answerable":
                self.public_sources = "not_answerable"
                self.status = "not_answerable"
                self.limit_note = plan.get("limit_note", "").strip() or \
                    "The answer depends on information that is not in public sources."
                self.log(f"  can't be verified from public sources: {self.limit_note}")
            if not plan.get("in_scope", True):
                self.status = "out_of_scope"
                self.stop_note = plan.get("scope_note", "")
                briefing = ("## Bottom line\n- This question is outside Scout's scope, so no research was run: "
                            f"{self.stop_note or 'it asks for clinical or individual advice'}\n"
                            "- Scout covers public healthcare policy, regulation, payment rules, and market facts.\n"
                            "- Clinical questions go to a licensed clinician.\n\n"
                            "## Could not verify\n- Nothing was researched.\n")
            else:
                results = self.search(plan["queries"], sub_qs)
                if not results:
                    s = self.search_stats
                    raise SearchUnavailable(
                        f"search returned 0 results ({self.search_provider}: {s['empty']} empty, {s['failed']} failed "
                        "answers). The search service is likely rate-limited or down; this is not a research result. "
                        "Retry later.")
                pages = self.read(self.choose(results, sub_qs))
                for pg in pages:
                    pg.tier = tier_for(pg.final_url)
                claims = self.extract(pages, sub_qs)
                if not claims:
                    self.stop_note = (f"no candidate claims: {len(pages)} pages read, "
                                      f"{len(self.skipped)} sources skipped (see skipped_sources)")
                    self.log(f"  {self.stop_note}")
                claims = self.verify_quotes(claims)
                claims = self.check_support(claims)
                conflicts = self.find_conflicts(claims)
                briefing = self.write_briefing(claims, conflicts)
        except SearchUnavailable as e:
            self.status, self.stop_note = "search_unavailable", str(e)
            self.log(f"STOPPED: {e}")
        except BudgetExceeded as e:
            self.status, self.stop_note = "stopped_at_cap", str(e)
            self.log(f"STOPPED at cost cap: {e}")
        except (llm.BadModelOutput, mhp_llm.LLMError) as e:
            self.status, self.stop_note = "error", f"{type(e).__name__}: {e}"
            self.log(f"ERROR: {self.stop_note}")
        if not briefing:
            briefing = ("## Bottom line\n- Scout stopped before writing a briefing "
                        f"({self.stop_note or 'no verified claims'}).\n")
        header = f"# Research briefing\n_Question: {self.q}_  \n_Prepared {self.today} by Scout for Meridian Health Partners (fictional client)._\n\n"
        if self.limit_note and self.status != "out_of_scope":
            header += (f"> **Can't be verified from public sources.** {self.limit_note} "
                       "Everything below is public background, not an answer to the question.\n\n")
        md = header + briefing.strip() + "\n\n" + self._sources_md(claims) + f"\n\n---\n*{DISCLAIMER}*\n"
        result = {
            "case_id": self.case_id,
            "status": self.status,
            "briefing_md": md,
            "claims": [{
                "id": c["id"],
                "text": c["text"],
                "citations": [{"url": c["page"].final_url, "title": c["page"].title, "quote": c["quote"],
                               "tier": c["page"].tier, "accessed": c["page"].fetched_at}],
                "support": c["support"],
                "confidence": c["confidence"],
                "rule_status": c["status"],
                "conflict_group": c.get("conflict_group"),
                "page_changed_since_first_read": c.get("drift", False),
                "narrowed_from": c.get("original_text"),
            } for c in claims],
            "conflicts": conflicts,
            "unverified": self.unverified,
            "confidence": round(sum(c["confidence"] for c in claims) / len(claims), 2) if claims else 0.0,
            "sub_questions": sub_qs,
            "skipped_sources": self.skipped,
            "cost_usd": round(self.meter.spent_usd, 4),
            "search_provider": self.search_provider,
            "search_stats": self.search_stats,
            "public_sources": self.public_sources,
            "limit_note": self.limit_note,
            "usage": {"model": self.m_main, "fast_model": self.m_fast,
                      "input_tokens": self.meter.tokens_in, "output_tokens": self.meter.tokens_out,
                      "cache_read_tokens": self.meter.cache_read, "cache_write_tokens": self.meter.cache_write,
                      "searches": self.meter.searches, "search_cost_usd": round(self.meter.search_usd, 4),
                      "cost_usd": round(self.meter.spent_usd, 4), "calls": self.meter.calls},
            "latency_ms": int(self.elapsed() * 1000),
            "stop_note": self.stop_note,
        }
        self.log(f"Done in {self.elapsed():.0f} s, cost ${self.meter.spent_usd:.3f}, "
                 f"{len(claims)} verified claims, {len(self.unverified)} could not verify, "
                 f"cache read {self.meter.cache_read} / written {self.meter.cache_write} tokens")
        return result
