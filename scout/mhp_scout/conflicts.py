"""Deterministic parts of conflict detection.

The same evidence must always give the same conflicts. So:
1. Code rules flag the clear numeric cases with no model involved: two sources giving different values, in
   the same unit, for the same measure (shortage, conversion factor, savings ...).
2. Every other candidate pair gets a model ruling, and each ruling is saved under the two quotes and their
   pages, so a rerun on the same evidence reuses the same verdict instead of asking again.
"""
import hashlib
import json
import re

from . import config
from .textutil import keywords, normalize

# Words for the same measure; a pair must share a group to be compared by the code rule.
MEASURES = {
    "shortage": {"shortage", "shortages", "shortfall", "shortfalls", "deficit", "deficits"},
    "conversion factor": {"conversion"},
    "savings or spending": {"savings", "expenditures", "spending", "outlays"},
    "payment change": {"update", "increase", "decrease", "cut", "cuts", "reduction"},
}
_MEASURE_WORDS = set().union(*MEASURES.values())
GENERIC = {"cms", "medicare", "payment", "payments", "rule", "final", "proposed", "percent", "will", "would",
           "year", "under", "also", "than", "more", "less", "have", "has", "the", "source", "states", "approximately",
           "about", "nation", "united", "states", "estimated", "estimates", "projected", "projects", "up",
           "between", "least", "first", "new", "fiscal", "calendar", "including", "which", "their", "this"}
_REF = re.compile(r"\b(?:section|sec\.|H\.R\.|S\.|Pub\.? ?L\.?|Public Law)\s*[\d\-]+", re.I)
_YEAR = re.compile(r"^(?:19|20)\d\d$")
_VAL = re.compile(r"(\$)?\s?(\d[\d,]*(?:\.\d+)?)\s*(%|percent|percentage points?|million|billion)?", re.I)


def values(text: str) -> dict[str, set[str]]:
    """Numbers by unit: pct, usd, count. Years and section/bill numbers are left out."""
    out = {"pct": set(), "usd": set(), "count": set()}
    for _, unit, v in _numbers(text):
        out[unit].add(v)
    return out


def _numbers(text: str):
    """(position, unit, value) for each number that is not a year or a section/bill number."""
    t = _REF.sub(" ", normalize(text or ""))
    for m in _VAL.finditer(t):
        dollar, num, unit = m.group(1), m.group(2).replace(",", "").rstrip("."), (m.group(3) or "").lower()
        if _YEAR.match(num) and not dollar and not unit:
            continue
        if len(num.replace(".", "")) < 2 and not unit:
            continue
        scale = {"million": "e6", "billion": "e9"}.get(unit, "")
        kind = "pct" if (unit.startswith("percent") or unit == "%") else "usd" if dollar else "count"
        yield m.start(), kind, num + ("" if kind == "pct" else scale)


def measured(text: str) -> dict[str, dict[str, set[str]]]:
    """For each measure, the values it is stated with: a number belongs to a measure when a measure word is
    among the 8 words before it or the word right after it ("shortage of up to 86,000", "a 2.31 percent
    decrease"). Numbers far from any measure word (e.g. "7,488 Health Professional Shortage Areas") are not used."""
    t = _REF.sub(" ", normalize(text or ""))
    out: dict[str, dict[str, set[str]]] = {}
    for pos, kind, v in _numbers(text):
        words_before = re.findall(r"[a-z\-]+", t[:pos].lower())
        before = words_before[-8:]
        # "the conversion factor for qualifying alternative payment model (APM) participants is $33.58": CMS's
        # wording puts the measure further from the number, so "conversion" counts within 12 words.
        if "conversion" in words_before[-12:]:
            before = before + ["conversion"]
        after = re.findall(r"[a-z\-]+", t[pos:pos + 40].lower())
        after = [w for w in after if w not in ("percent", "percentage", "points", "million", "billion")][:1]
        near = set(before) | set(after)
        for name, ws in MEASURES.items():
            if near & ws:
                if name == "payment change" and kind != "pct":
                    continue
                out.setdefault(name, {}).setdefault(kind, set()).add(v)
    return out


def topic_words(c: dict) -> set[str]:
    return {w for w in keywords(c["text"] + " " + c["quote"]) if not any(ch.isdigit() for ch in w)} - GENERIC


def measure_of(words: set[str]) -> set[str]:
    return {name for name, ws in MEASURES.items() if words & ws}


# Scope words: two figures for the same measure but a different place or group ("8,640 primary care physicians
# in Texas" vs "139,940 physicians nationally") are not a conflict on their face. Such pairs skip the code rule
# and go to a saved model ruling instead (found with the frozen corpus, 2026-12-13).
_SUBNATIONAL = re.compile(r"\b(statewide|state's|regional|region|county|counties|rural|nonmetropolitan|metropolitan|"
                          r"border|valley|alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|"
                          r"florida|georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|"
                          r"maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|"
                          r"ohio|oklahoma|oregon|pennsylvania|tennessee|texas|utah|vermont|virginia|washington|"
                          r"wisconsin|wyoming)\b", re.I)
_GROUP = re.compile(r"\b(primary care|psychiatr\w*|pediatric\w*|surg\w*|obstetric\w*|nurs\w*|"
                    r"behavioral health|mental health|dental|dentist\w*|pharmac\w*)\b", re.I)


def scope(text: str) -> tuple[bool, frozenset]:
    """(names a state or region, the specialty or workforce groups named)."""
    return bool(_SUBNATIONAL.search(text)), frozenset(m.lower()[:7] for m in _GROUP.findall(text))


def code_rule(a: dict, b: dict) -> tuple[str, str] | None:
    """(measure, plain-words reason) when the code rule calls the pair a conflict, else None."""
    if a["page"].url == b["page"].url:
        return None
    wa, wb = topic_words(a), topic_words(b)
    specific = (wa & wb) - _MEASURE_WORDS
    # Proposed vs final is not decided here: whether the final rule changed the proposal ("finalizing the
    # volume control method" vs "proposing the PFS rate") or kept it ("exempting rural SCHs" both times) needs a
    # reading, so those pairs always go to a saved model ruling (see candidate_pairs).
    if scope(a["text"] + " " + a["quote"]) != scope(b["text"] + " " + b["quote"]):
        return None
    ma, mb = measured(a["text"] + " " + a["quote"]), measured(b["text"] + " " + b["quote"])
    for m in sorted(set(ma) & set(mb)):
        if len(specific) < (2 if m == "payment change" else 1):
            continue
        for unit in ("pct", "usd", "count"):
            x, y = ma[m].get(unit, set()), mb[m].get(unit, set())
            if x and y and not (x & y):
                return m, f"different {m} values: {', '.join(sorted(x))} vs {', '.join(sorted(y))}"
    return None


def candidate_pairs(claims: list[dict], limit: int = 40) -> list[tuple[str, str]]:
    """Pairs worth a ruling, ranked the same way every time: different sources first, then a shared measure,
    then shared topic words; ties broken by claim id order."""
    info = [(c, topic_words(c), values(c["text"] + " " + c["quote"])) for c in claims]
    scored = []
    for i in range(len(info)):
        for j in range(i + 1, len(info)):
            (a, wa, va), (b, wb, vb) = info[i], info[j]
            shared = len(wa & wb)
            if shared < 1:
                continue
            diff_vals = any(va[u] and vb[u] and va[u] != vb[u] for u in va)
            status = {a.get("status"), b.get("status")} == {"proposed_rule", "final_rule"} and shared >= 3
            if not (diff_vals or status):
                continue
            score = (a["page"].url != b["page"].url) * 100 + bool(measure_of(wa) & measure_of(wb)) * 50 + shared
            scored.append((-score, i, j, a["id"], b["id"]))
    scored.sort()
    return [(x[3], x[4]) for x in scored[:limit]]


# ---- saved rulings: same two quotes on the same two pages -> same verdict ----
def _key(a: dict, b: dict, prompt: str) -> str:
    sides = sorted([f"{a['page'].final_url}\n{normalize(a['quote'])}", f"{b['page'].final_url}\n{normalize(b['quote'])}"])
    return hashlib.sha256(("\n\n".join(sides) + "\n\n" + prompt).encode("utf-8")).hexdigest()[:32]


def _dir():
    d = config.CACHE_DIR / "conflicts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_ruling(a: dict, b: dict, prompt: str) -> dict | None:
    p = _dir() / (_key(a, b, prompt) + ".json")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def put_ruling(a: dict, b: dict, prompt: str, ruling: dict) -> None:
    try:
        (_dir() / (_key(a, b, prompt) + ".json")).write_text(json.dumps(ruling), encoding="utf-8")
    except OSError:
        pass


def groups(pairs: list[tuple[str, str]]) -> list[list[str]]:
    """Join conflict pairs that share a claim into one group (sorted, stable)."""
    parent: dict[str, str] = {}
    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in pairs:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb, key=_idnum)] = min(ra, rb, key=_idnum)
    comp: dict[str, list[str]] = {}
    for x in parent:
        comp.setdefault(find(x), []).append(x)
    return sorted((sorted(v, key=_idnum) for v in comp.values()), key=lambda g: _idnum(g[0]))


def _idnum(cid: str) -> int:
    m = re.search(r"\d+", cid)
    return int(m.group(0)) if m else 0
