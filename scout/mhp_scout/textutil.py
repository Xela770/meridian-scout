"""Normalization (shared by caching and quote checks) and passage selection."""
import re
import unicodedata

_QUOTES = {"‘": "'", "’": "'", "‚": "'", "‛": "'", "“": '"', "”": '"',
           "„": '"', "′": "'", "″": '"', "–": "-", "—": "-", "−": "-",
           " ": " ", " ": " ", " ": " ", "­": "", "​": ""}


def normalize(text: str, lower: bool = True) -> str:
    """Same rule for stored text and quotes: NFKC, plain quotes/dashes, single spaces, lowercase (optional)."""
    t = unicodedata.normalize("NFKC", text or "")
    for k, v in _QUOTES.items():
        t = t.replace(k, v)
    t = re.sub(r"\s+", " ", t).strip()
    return t.lower() if lower else t


def blocks(text: str) -> list[str]:
    """Units a quote may not cross. PDFs: one page each (lines wrap mid-sentence). HTML: one line each
    (the extractor writes one paragraph, heading, list item or table row per line), so a quote can never
    stitch two separate elements that a reader or another checker would see apart."""
    if "[page " in text:
        return [b for b in re.split(r"\n(?=\[page \d+\])", text) if b.strip()]
    return [b for b in text.split("\n") if b.strip()]


def quote_in_block(quote: str, text: str) -> bool:
    """Strict check: case-sensitive, inside one block, after whitespace/quote-mark normalization."""
    q = normalize(quote, lower=False).strip(" .\"'")
    if not q:
        return False
    return any(q in normalize(b, lower=False) for b in blocks(text))


def quote_in(quote: str, text: str) -> bool:
    q = normalize(quote).strip(" .\"'")
    return bool(q) and q in normalize(text)


def split_passages(text: str, size: int = 1200) -> list[str]:
    """Cut text into ~size-character passages on paragraph boundaries."""
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=\[page \d+\])", text) if p.strip()]
    out, buf = [], ""
    for p in paras:
        if len(buf) + len(p) > size and buf:
            out.append(buf)
            buf = ""
        while len(p) > size * 2:
            out.append(p[:size])
            p = p[size:]
        buf = (buf + "\n\n" + p) if buf else p
    if buf:
        out.append(buf)
    return out


_STOP = set("the a an of to in for on and or what which how are is was be by with that this from at as it "
            "do does did our mhp's mhp any there their about affect affects change changes".split())


def keywords(*texts: str) -> set[str]:
    words = set()
    for t in texts:
        for w in re.findall(r"[a-z0-9][a-z0-9\-\.%]+", (t or "").lower()):
            if w not in _STOP and len(w) > 2:
                words.add(w.strip("."))
    return words


def top_passages(text: str, query_terms: set[str], max_chars: int = 24000) -> list[tuple[int, str]]:
    """Return the best-scoring passages (index, text) up to max_chars, in document order.
    The model only quotes from these, and every quote is checked against the full page."""
    passages = split_passages(text)
    if sum(len(p) for p in passages) <= max_chars:
        return list(enumerate(passages))
    scored = []
    for i, p in enumerate(passages):
        lw = p.lower()
        score = sum(lw.count(w) for w in query_terms)
        if re.search(r"\d", p):
            score += 1
        scored.append((score, i, p))
    scored.sort(key=lambda x: (-x[0], x[1]))
    keep, total = [], 0
    for score, i, p in scored:
        if total + len(p) > max_chars:
            continue
        keep.append((i, p))
        total += len(p)
    return sorted(keep)


_NUM = re.compile(r"\$?\d[\d,]*(?:\.\d+)?\s*(?:%|percent|percentage points?|million|billion)?", re.I)


def numbers(text: str) -> set[str]:
    """Numbers, years, percents and dollar amounts in a text, in one normal form
    ("2.9 percent" -> "2.9%", "$1,200" -> "1200", "CY 2027" -> "2027"). Single digits are ignored."""
    out = set()
    for m in _NUM.finditer(normalize(text)):
        tok = m.group(0).replace("$", "").replace(",", "").strip()
        tok = re.sub(r"\s*(percent|percentage points?)$", "%", tok)
        tok = re.sub(r"\s+", "", tok)
        core = re.sub(r"[^\d.]", "", tok).rstrip(".")
        if len(core.replace(".", "")) < 2 and "%" not in tok:
            continue
        out.add(tok.rstrip("."))
    return out


_ACRO = re.compile(r"\b[A-Z][A-Za-z]*[A-Z][A-Za-z]*\b|\b\d+[A-Za-z]+\b|\b[A-Z]{2,}\d*\b")


def key_terms(text: str) -> set[str]:
    """Acronyms and coded names (OPPS, HOPD, 340B, MedPAC) that a claim must not add beyond its quote."""
    return {m.group(0) for m in _ACRO.finditer(text or "")}


def years(text: str) -> set[str]:
    return set(re.findall(r"(?<!\d)(20[1-4]\d)(?!\d)", text or ""))


def quote_in_raw(quote: str, raw_text: str) -> bool:
    """Case-sensitive check against the page's plain visible text (second, independent rendering)."""
    if not raw_text:
        return True
    q = normalize(quote, lower=False).strip(" .\"'")
    return bool(q) and q in normalize(raw_text, lower=False)


_FILLER = set("""the and for with that this these those from into onto over under than then they them their there
which while when where what will would shall should could also been being have has had does about after before
between during each more most less such only other some same very source page document states state says reports
report according notes note""".split())


def _stem(w: str) -> str:
    return w[:4]


def uncovered_words(claim: str, quote: str, title: str = "") -> tuple[list[str], list[str]]:
    """Content words of the claim that appear nowhere in the quote or page title (prefix match, 5 letters).
    Returns (capitalized names, other words)."""
    pool = {_stem(w) for w in re.findall(r"[a-z0-9]+", normalize(quote + " " + title))}
    caps, other = [], []
    toks = re.findall(r"[A-Za-z][A-Za-z\-']+", claim or "")
    for i, w in enumerate(toks):
        lw = w.lower().strip("'")
        if len(lw) < 4 or lw in _FILLER:
            continue
        parts = [p for p in lw.split("-") if p]
        if all(_stem(p) in pool for p in parts):
            continue
        (caps if (w[0].isupper() and i > 0) else other).append(w)
    return caps, other


def exact_span(quote: str, text: str) -> str:
    """The page's own characters for a quote that matched after normalization (curly quotes, dashes, odd
    spaces), so any checker that searches the page for the cited text finds it as-is. '' if not found."""
    if not quote or not text:
        return ""
    norm, where = [], []                       # normalized chars and the original index of each
    prev_space = True
    for i, ch in enumerate(text):
        piece = unicodedata.normalize("NFKC", ch)
        piece = "".join(_QUOTES.get(c, c) for c in piece)
        for c in piece:
            if c.isspace():
                if prev_space:
                    continue
                c, prev_space = " ", True
            else:
                prev_space = False
            norm.append(c)
            where.append(i)
    q = normalize(quote, lower=False).strip(" .\"'")
    pos = "".join(norm).find(q)
    if not q or pos < 0:
        return ""
    return text[where[pos]: where[pos + len(q) - 1] + 1]
