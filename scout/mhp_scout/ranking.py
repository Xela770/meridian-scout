"""Source picking before the page limit: rewrite risky query words, drop obvious junk, and rank search
results by how well their title and address match the question, with official sources first.
Web search engines behind SearXNG read "CY" as a word on its own (YouTube, cubic-yard calculators,
acronym sites), and often return home pages and sign-in pages; none of those can hold a citable fact."""
import re
from urllib.parse import urlparse

from .textutil import key_terms, keywords, years
from .tiers import host_of

JUNK_HOSTS = {
    "youtube.com", "youtu.be", "calculatorsoup.com", "acronymfinder.com", "thefreedictionary.com",
    "merriam-webster.com", "dictionary.com", "britannica.com", "wikipedia.org", "wiktionary.org",
    "facebook.com", "instagram.com", "tiktok.com", "x.com", "twitter.com", "pinterest.com", "reddit.com",
    "quora.com", "linkedin.com", "amazon.com", "webmd.com", "healthencyclopedia.org", "mayoclinic.org",
    "microsoft.com", "usnews.com", "cygames.co.jp", "abbreviations.com", "allacronyms.com",
    # seen in Scout's search cache: calendar, slang, lyrics, film, retail and programming sites
    "timeanddate.com", "calendar.google.com", "print-a-calendar.com", "quickcalendars.com", "calendarlabs.com",
    "slangwise.com", "slangwordz.com", "urbandictionary.com", "genius.com", "imdb.com", "stackoverflow.com",
    "springfield-armory.com", "priceindustries.com", "pricechopper.com", "duckduckgo.com", "tinyurl.com",
    "dictionary.cambridge.org", "collinsdictionary.com", "vocabulary.com",
    # run 2026-12-12-05: more calendar, APM-namesake, hospital-directory and insurance-shop pages
    "outlook.office.com", "monthlycalendar.net", "calendarpedia.com", "calendar-12.com", "vertex42.com",
    "apmterminals.com", "apm.mc", "apm.org.uk", "apmmusic.com", "apm.net.au", "opploans.com", "parade.com",
    "yelp.com", "healthgrades.com", "healthsherpa.com", "ontheworldmap.com", "healthinsurance.org",
}
_JUNK_URL = re.compile(r"(log-?in|sign-?in|sign-?on|logon|/account|/adfs/|/auth\b|//register\.|/portal\b|"
                       r"calculator|/dictionary/)", re.I)
# "//register." only: a bare "register." also matched federalregister.gov, so every Federal Register page was
# thrown away as a sign-in page (found by the independent review, 2026-12-13).
_JUNK_TITLE = re.compile(r"\b(log ?in|sign ?in|calculator|definition|what does .* stand for)\b", re.I)
_EXTRA_STOP = {"site", "gov", "www", "http", "https", "com", "org", "html", "htm", "pdf", "index"}


# Words that steer the search engines behind SearXNG off topic when a query starts with them (seen in Scout's
# cache: "calendar ..." -> calendar sites, "hospital ..." -> hospital encyclopedia pages, "2027 ..." -> an
# unrelated "27" event, "site-neutral ..." -> dictionary pages for "site").
_WEAK_LEAD = {"calendar", "year", "fiscal", "cy", "fy", "hospital", "hospitals", "physician", "physicians",
              "medicare", "medicaid", "cms", "hhs", "site-neutral", "the", "a", "an", "what", "how", "new",
              "final", "proposed", "rule", "health", "medical", "doctor", "doctors", "price", "drug", "drugs"}


_CODE = re.compile(r"^(?:OPPS|IPPS|MPFS|PFS|ESRD|ASC|HOPD|GME|340B|HRSA|AAMC|MedPAC|MACPAC|KFF|GAO|CBO|OIG|AHA|"
                   r"MFN|IRA|ACA|CHIP|MIPS|APM|NCHWA|QPP)$", re.I)


def expand_query(q: str) -> str:
    """Keep the planner's query as written, except spell out "CY"/"FY" before a year ("CY 2027" ->
    "calendar year 2027", the wording CMS titles use). The engines behind SearXNG read "CY" alone as a word
    (YouTube, cubic-yard calculators). Reordering queries or leading with a bare code such as "OPPS" (tried in
    run 07) pulled slang and dictionary pages instead of the rules, so queries are not otherwise rewritten.
    Calendar and dictionary sites that "calendar year" also pulls in are dropped later as junk."""
    q = re.sub(r"\bCY\s?(20\d\d)\b", r"calendar year \1", q, flags=re.I)
    q = re.sub(r"\bFY\s?(20\d\d)\b", r"fiscal year \1", q, flags=re.I)
    return " ".join(q.split())


def junk_reason(url: str, title: str = "") -> str:
    h = host_of(url)
    if any(h == d or h.endswith("." + d) for d in JUNK_HOSTS):
        return "junk source (video, dictionary, encyclopedia, social or unrelated site)"
    path = urlparse(url).path or "/"
    if path.strip("/").lower() in ("", "en", "en-us", "home", "index.html", "about", "about-us", "about-cms",
                                   "contact", "contact-us", "careers", "plan-compare", "medicare", "sign-up"):
        return "home page (no citable fact)"
    if _JUNK_URL.search(url) or _JUNK_TITLE.search(title or ""):
        return "sign-in, calculator or definition page"
    return ""


# Program codes and the words their official titles use, so "OPPS" matches "Hospital Outpatient Prospective
# Payment System" pages and not the fee schedule pages that share "Calendar Year 2027".
CODE_WORDS = {
    "opps": "hospital outpatient prospective payment", "ipps": "inpatient prospective payment",
    "pfs": "physician fee schedule", "mpfs": "physician fee schedule", "asc": "ambulatory surgical center",
    "esrd": "end-stage renal disease", "snf": "skilled nursing facility", "irf": "inpatient rehabilitation",
    "ltch": "long-term care hospital", "hopd": "hospital outpatient department", "ma": "medicare advantage",
    "gme": "graduate medical education", "mfn": "most favored nation", "aamc": "aamc",
    "340b": "340b", "hrsa": "hrsa", "medpac": "medpac", "kff": "kff",
}
# Words that appear in almost every result for policy questions; they count, but little.
GENERIC = {"calendar", "year", "fiscal", "final", "rule", "rules", "proposed", "cms", "medicare", "hhs",
           "federal", "update", "updates", "new", "change", "changes", "impact", "mean", "means", "sources",
           "agree", "through", "policy", "payment", "payments", "hospital", "hospitals", "health", "program",
           "mhp", "meridian", "partners", "does", "did", "will", "about", "current", "latest"}


_TRACKING = re.compile(r"^(utm(_[a-z]+)?|trk|ref|refsrc|fbclid|gclid|mc_cid|mc_eid|cmpid|source)$", re.I)


def canonical_url(url: str) -> str:
    """The same page reached with tracking parameters (?utm_..., ?trk=...) counts once."""
    from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
    p = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not _TRACKING.match(k)]
    return urlunsplit((p.scheme, p.netloc.lower(), p.path, urlencode(q), ""))


class Relevance:
    """Score = 2 per specific question word in the title or address, 1 per generic word, 3 per year,
    4 per program code (or its official wording, e.g. OPPS = hospital outpatient prospective payment)."""
    def __init__(self, question: str, sub_questions: list[str]):
        text = re.sub(r"\bCY\s?(20\d\d)\b", r"calendar year \1", " ".join([question, *sub_questions]))
        self.words = {w for w in keywords(text) if w not in _EXTRA_STOP and not w.isdigit()}
        # Years come from the question only: sub-questions add dates such as "as of December 2026", which
        # made pages like "Physician Workforce: Projections, 2024-2039" score as "about another year".
        self.years = years(question)
        self.codes = {t.lower() for t in key_terms(question)
                      if t.lower() not in GENERIC and t.lower() not in ("us", "usa", "u.s", "cy", "fy", "vp")}
        self.words -= self.codes

    def score(self, url: str, title: str) -> int:
        hay = (title + " " + re.sub(r"[/\-_.?=&]+", " ", url)).lower()
        tokens = set(re.findall(r"[a-z0-9%]+", hay))
        s = sum(1 if w in GENERIC else 2 for w in self.words if w in tokens)
        s += sum(3 for y in self.years if y in tokens)
        for c in self.codes:
            phrase = CODE_WORDS.get(c, c).split()
            if c in tokens or all(w in tokens for w in phrase):
                s += 4
        named = set(re.findall(r"(?<!\d)20[1-4]\d(?!\d)", hay))
        if self.years and named and not (named & self.years):
            s -= 6                      # the page is about another year
        return s


GOOD = 4          # e.g. two specific words, or a year and a code


TIER_POINTS = {1: 3, 2: 2, 3: 1, 4: 0}


_FILLER = {"what", "which", "how", "when", "where", "who", "why", "does", "did", "will", "would", "should", "could",
           "can", "our", "we", "us", "you", "your", "they", "their", "there", "this", "that", "these", "those",
           "with", "from", "about", "into", "for", "and", "the", "are", "is", "was", "were", "be", "been", "has",
           "have", "had", "team", "read", "tell", "give", "know", "need", "needs", "affect", "affects", "mean",
           "means", "much", "many", "mhp", "meridian", "partners", "network", "sources", "agree", "say", "says"}


def fallback_queries(question: str, years_: set, limit: int = 2) -> list[str]:
    """Code-built queries for when the planner's queries found too little. They keep every content word of the
    question (the review of 2026-12-13 found the old version dropped key words such as "physician fee schedule",
    leaving "schedule conversion factor 2027"); only filler words go. Query 1 keeps the question's word order
    but never starts with a weak lead word (calendar, physician, Medicare...): the first program name or code
    moves to the front. Query 2 is the program code spelled out, plus the specific words and the year.
    No site: filters (the engines behind SearXNG ignore them)."""
    text = re.sub(r"\bCY\s?(20\d\d)\b", r"calendar year \1", question, flags=re.I)
    text = re.sub(r"\bFY\s?(20\d\d)\b", r"fiscal year \1", text, flags=re.I)
    toks = [t for t in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]*", text)
            if t.lower() not in _FILLER and (len(t) > 2 or t.isdigit())]
    toks = list(dict.fromkeys(toks))
    if not toks:
        return []
    codes = [t for t in toks if _CODE.match(t)]
    lead = next((i for i, t in enumerate(toks)
                 if t.lower() not in _WEAK_LEAD and not t.isdigit() and t.lower() not in GENERIC), 0)
    if codes:
        lead = toks.index(codes[0])
    q1 = toks[lead:] + toks[:lead]
    spelled = [CODE_WORDS[c.lower()] for c in codes[:1] if CODE_WORDS.get(c.lower(), c.lower()) != c.lower()]
    # A program's full name written out in the question ("physician fee schedule") leads as one phrase.
    low = " ".join(t.lower() for t in toks)
    named = next((p for p in sorted(set(CODE_WORDS.values()), key=len, reverse=True)
                  if " " in p and f" {p} " in f" {low} "), None)
    if named and not codes:
        n = len(named.split())
        at = next(i for i in range(len(toks)) if " ".join(t.lower() for t in toks[i:i + n]) == named)
        q1 = toks[at:at + n] + toks[:at] + toks[at + n:]
        spelled = [named]
    specific = [t for t in toks if t.lower() not in GENERIC and t.lower() not in _WEAK_LEAD and not t.isdigit()]
    y = sorted(years_)
    q2 = list(dict.fromkeys(spelled + codes[:2] + [t for t in specific if t.lower() not in " ".join(spelled).split()][:6] + y))
    qs = [" ".join(q1), " ".join(q2)]
    out = []
    for q in qs:
        q = " ".join(q.split())
        if q and q not in out:
            out.append(q)
    return out[:limit]
