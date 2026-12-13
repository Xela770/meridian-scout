STATUS: OPEN
AGENT: scout

## Run it (exact command from the agent's folder, Windows PowerShell)
```
cd "E:\770\app\Codex Crafter\workspace\meridian-health-partners\scout"
..\shared\mhp-run.cmd .\.venv\Scripts\python.exe -m mhp_scout.ask --pick 1          # demo question 1-5
..\shared\mhp-run.cmd .\.venv\Scripts\python.exe -m mhp_scout.ask "your question"   # any question
..\shared\mhp-run.cmd .\.venv\Scripts\python.exe -m mhp_scout.ask --pick 1 --model together:deepseek-ai/DeepSeek-V4.1-Flash   # any provider. DeepSeek models: US-based zero-data-retention (ZDR) hosts only, such as Amazon Bedrock, Together AI, Fireworks AI. Never DeepSeek's own API (api.deepseek.com).
```
Writes `out\briefing-<time>.md` and `.json`. Keys come only from Alex's vault: `..\shared\mhp-run.cmd` puts them into that one program's environment [ALEX 2026-12-10]. Provider and model settings load from `..\shared\api-keys.env` (settings only, no keys). If model or search credentials are missing, both commands print `SHELVED: ...` and exit with code 2 (no crash, no spend).

## Eval entry point (required)
Command: `..\shared\mhp-run.cmd .\.venv\Scripts\python.exe -m mhp_scout.eval_entry --in <cases.jsonl> --out <results.jsonl> [--model <ref>]`
- Reads one JSON case per line, writes one JSON result per line, same `case_id`. Progress goes to stderr.
- No human interaction. One failing case writes a result with `status: "error"` and the run continues.
- Spend: `MHP_MAX_USD_PER_RUN` is read as a **per-question** ceiling [ALEX 2026-12-09]. Scout stops each question at the lower of that and `SCOUT_MAX_USD_PER_QUESTION` (default $0.75). A question that hits the cap returns `status: "stopped_at_cap"` with whatever was verified so far. Worst case for N cases is N × $0.75; Proving Ground's own run cap applies on top.
- Token use, search count and cost logged per case (`usage`, `cost_usd`). `cost_usd` includes search cost.

## Input schema (JSON, with one example)
```json
{"case_id": "scout-001", "question": "What CY2027 Medicare outpatient payment rule changes affect MHP's imaging clinics?"}
```

## Output schema (JSON, with one example; include confidence and citations/evidence fields)
```json
{
  "case_id": "scout-001",
  "status": "ok | not_answerable | stopped_at_cap | out_of_scope | search_unavailable | error",
  "briefing_md": "# Research briefing ... [C1] ... ## Sources ... Not legal advice.",
  "claims": [{
    "id": "C1",
    "text": "CMS finalized a 2.9% OPPS update for CY2027.",
    "citations": [{"url": "https://www.cms.gov/...", "title": "...", "quote": "exact span from the page",
                   "tier": 1, "accessed": "2026-12-10T05:00:00+00:00"}],
    "support": "supported | partial",
    "confidence": 0.95,
    "rule_status": "final_rule | proposed_rule | guidance | law | estimate | commentary | other",
    "conflict_group": "G1 or null",
    "page_changed_since_first_read": false,
    "narrowed_from": "original wording if the support check narrowed the claim to what its quote says, else null"
  }],
  "conflicts": [{"group": "G1", "claim_ids": ["C1", "C3"], "topic": "...", "explanation": "proposed vs final",
                 "governing_claim_id": "C1", "why_governs": "..."}],
  "unverified": [{"text": "...", "url": "...", "quote": "...", "reason": "quoted text not found on the page"}],
  "confidence": 0.82,
  "sub_questions": ["..."],
  "skipped_sources": [{"url": "...", "reason": "robots.txt disallows | over page limit | ..."}],
  "cost_usd": 0.41,
  "search_provider": "searxng | brave | tavily",
  "search_stats": {"live": 4, "cached": 3, "empty": 0, "failed": 0},
  "public_sources": "answerable | not_answerable",
  "limit_note": "one sentence on what cannot be verified from public sources, else empty",
  "usage": {"model": "anthropic:claude-sonnet-5-5", "fast_model": "anthropic:claude-haiku-5-5",
            "input_tokens": 52000, "output_tokens": 9000, "cache_read_tokens": 30000, "cache_write_tokens": 6000, "searches": 12, "search_cost_usd": 0.06,
            "cost_usd": 0.41, "calls": [{"step": "extract", "model": "...", "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}]},
  "search_provider": "searxng",
  "latency_ms": 118000,
  "stop_note": ""
}
```
- `search_unavailable`: every search answer came back empty or failed (the search service is rate-limited or down). `stop_note` starts with "search returned 0 results". This is not a research result; rerun later.
- Search load: at most 8 queries per question; results are cached in `cache/search` for 24 h (`SCOUT_SEARCH_CACHE_HOURS`) and reused; SearXNG answers are read 30 results deep (one request, no extra load on the engines; paid providers 8), and the result count is part of the cache key; searching stops once 20 relevant results are in; 2 s between live SearXNG queries, doubling after an empty answer; searching stops after 3 empty or failed answers in a row.
- Search wording: planned queries run as written, except "CY 2027"/"FY 2027" is spelled out as "calendar year 2027"/"fiscal year 2027" (the engines behind SearXNG read "CY" alone as a word). The planner writes queries the way official titles phrase them, starting with the program's full name plus acronym, naming the publisher in plain words (CMS fact sheet, Federal Register), with no site: operators (the engines ignore them) and no single common lead word (calendar, hospital, physician, Medicare). If fewer than 4 relevant results come back, up to 2 code-built queries run (within the 12-search limit); they use the question's specific words only.
- Grading mode [ALEX 2026-12-13]: `--minweb` on `mhp_scout.ask` and `mhp_scout.eval_entry` (or `SCOUT_SEARCH=minweb`) runs Scout against the frozen mini web in `shared\datasets\scout\minweb\pages` (31 made-up pages: relevant sources, junk, outdated versions, planted disagreements; `.minweb.test` addresses). Search is Scout's built-in stand-in (word-match ranking, 30 results per query, fixed order), and page reads and quote re-checks come from the corpus, so nothing goes to the internet, search costs $0, and the same question always gets the same search results. `search_provider` is `minweb`. Live SearXNG stays the default (demo mode). The answer key is not published.
- Reruns: the plan (sub-questions and queries) is saved per question for 24 h in `cache/plans` (`SCOUT_SEARCH_CACHE_HOURS`), so a rerun within a day sends the same queries and gets them from `cache/search`; score changes then reflect code, not new search results. Delete `cache/plans` and `cache/search` to force fresh searches.
- Source picking: before the page limit, results are filtered (videos, dictionaries, encyclopedias, social sites, home pages, sign-in pages go to `skipped_sources` with the reason) and ranked by how well title and address match the question (program codes match their official wording, e.g. OPPS = hospital outpatient prospective payment; pages naming only other years rank lower), plus points for source tier. For answerable questions, open page slots (up to 10) are filled with the best loosely matching pages; the rest are skipped as "not relevant to the question". Questions marked not_answerable read at most 5 pages. A page that fails, has almost no text (under 600 characters, e.g. built by JavaScript), repeats a page already read, or is a 5th page from one site is replaced by the next-best result (reason in `skipped_sources`). Results that differ only by tracking parameters (?utm, ?trk) count once. Year matching for ranking uses the question's years only. Reading stops on time only after 8 pages and once the time target (180 s) has passed.
- `status: not_answerable` (and `public_sources: not_answerable`) when the core answer cannot exist publicly (MHP's own internal figures, or a rule or year not yet published). The briefing then opens with "> **Can't be verified from public sources.** <limit_note> Everything below is public background, not an answer to the question.", the first Bottom line bullet says so, and claims are presented only as background with their own year. At most 5 pages are read for such questions. For these questions only, a claim whose quote and text name no year takes the page title's years for the year check.
- Each cited quote is the page's own text (original quote marks and dashes, whitespace collapsed), taken from the page after the normalized match succeeds.
- Out-of-scope questions (clinical decisions such as which drug, dose, test or switch is right for patients, even when the question also mentions prices or policy; individual legal advice, non-policy topics) return `status: "out_of_scope"`, a short briefing that says so, and no claims; no searching or fetching.
- Quotes must match the page word for word within one paragraph (or one PDF page), case-sensitive after whitespace and quote-mark normalization, on first read and on re-fetch. The quote must also appear in the page's plain visible text (a second rendering of the raw page, scripts and styles removed), so text stitched together by the reader is rejected.
- If the question names a year, claims whose quote names only other years go to `unverified` with the reason. Years inside law names ("Bipartisan Budget Act of 2015", "Consolidated Appropriations Act, 2026") are ignored for this check. If the quote names no year, the claim also goes to `unverified` when its page (text, title and address) never names the question's year.
- Conflicts (deterministic; mhp_scout/conflicts.py): (1) Scout's code flags clear cases with no model call: two sources give different values, in the same unit, for the same measure (shortage, conversion factor, savings/spending, % payment change; the measure word must sit next to the number). (2) Every other candidate pair (ranked the same way every time, up to 40, always including proposed-vs-final pairs on the same policy) gets a model ruling: conflict (same factual question with different answers, or the final rule changed what was proposed) / same_value (includes a final rule that kept the proposal unchanged) / different_topic (different laws, bills, awards or years). Rulings are saved in `cache/conflicts` under the two quotes and pages and reused on reruns. (3) The model's own list only supplies topic, explanation and governing source, one entry per quantity. Flagged pairs merge into one conflict whenever they share a claim. When Scout picks the governing claim: tier, then final over proposed, then newer.
- Claim text may only contain numbers, dates, acronyms and coded names (OPPS, 340B) that appear in its own quote (acronyms may also come from the page title). A claim that says more than its quote is narrowed to what the quote says and checked again; `supported` also requires every number in the claim to appear in the quote, and every other content word of the claim (names, labels, purposes) to appear in the quote or page title (local check, no tolerance). If the narrowed claim still fails, the claim is restated as the source's own words: `The source states: "<quote>"`, with `narrowed_from` holding the original.
- `claims` holds only claims whose quote was found on the page when read AND on the live page when re-fetched, and that a separate model call judged `supported` or `partial`. Unsupported claims go to `unverified`.
- Roles: `default` (or `--model`) runs extraction, conflicts and the briefing; `judge` runs the support check when its credentials exist (else `default`; `SCOUT_CHECK_MODEL` overrides); `fast` plans sub-questions and writes the search queries.
- Prompt caching (mhp_llm v1.2.0, on by default, 5 minutes): each call type has one fixed system prompt with no dates or question text; the question and sub-questions are cached once per question and reused for every page; page passages and claims come last. `usage.cache_read_tokens` / `usage.cache_write_tokens` give the totals, and each entry in `usage.calls` has its own.
- Claim `confidence` = the support checker's 0–1 confidence. Top-level `confidence` = mean over kept claims.
- `tier`: 1 government/regulator, 2 research, 3 trade press, 4 vendor/other (by domain).

## Model access [ALEX 2026-12-10: any provider] (added by Architect; see shared/MODEL-LAYER.md)
- Every model call goes through this agent's copy of `mhp_llm` (v1.0.0). The provider is set in `shared/api-keys.env`, never in code.
- `usage.model` is the full model ref, e.g. `anthropic:claude-sonnet-5-5` or `together:deepseek-ai/DeepSeek-V4.1-Flash` (DeepSeek models: US-based zero-data-retention (ZDR) hosts only, such as Amazon Bedrock, Together AI, Fireworks AI. Never DeepSeek's own API (api.deepseek.com).)
- `--model <ref>` replaces the main research model for that run.
- Search no longer uses any model's built-in web search. Scout's model writes the queries; Scout's code runs them through `mhp_search` (`MHP_SEARCH_PROVIDER` = searxng by default [ALEX 2026-12-10]: SearXNG self-hosted on Alex's PC, free, no key; Scout finds it on 127.0.0.1:8888 or :8080 unless `SEARXNG_URL` is set, and spaces queries 1 s apart. brave | tavily remain options), then fetches and checks pages as before. Search cost counts toward the per-question cap and is included in `cost_usd`.
- `search_provider` in each result names the search service used.

## Known limits
- Live web: results change over time; a page that fails on re-fetch drops its claims to `unverified`.
- Per question: max 12 searches, 10 pages, ~$0.75, ~3 min target [ALEX].
- Long rule documents: only the passages most relevant to the question are sent to the model; quotes are still checked against the full page text.
- PDFs without a text layer are skipped (no OCR). Login, paywall, and CAPTCHA pages are skipped, never bypassed.

## Demo mode (how Alex runs a live demo in under 60 seconds)
`..\shared\mhp-run.cmd .\.venv\Scripts\python.exe -m mhp_scout.ask --pick 1` (from the scout folder). Progress lines appear within seconds [ALEX: "under 60 s" = progress on screen within 60 s]; the full briefing takes about 1–3 minutes.
