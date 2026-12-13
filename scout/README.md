# Scout: evidence-backed research briefings

Scout answers a policy question for Meridian Health Partners, a fictional regional hospital network, with a one-page briefing. Every claim in the briefing quotes its source word for word. Scout re-reads each page to confirm the quote is really there, checks that the quote supports the claim, and flags sources that disagree, saying which one governs.

Pipeline: plan the question, search, pick sources (official first), read the pages, extract quoted claims, confirm each quote on the page, check support, find disagreements, and write the briefing.

## Run it

Keys come from Alex's vault through the launcher; nothing is typed or stored in this folder.

```
..\shared\mhp-run.cmd .\.venv\Scripts\python.exe -m mhp_scout.ask --pick 1
..\shared\mhp-run.cmd .\.venv\Scripts\python.exe -m mhp_scout.ask --minweb "How large is the projected physician shortage by 2036?"
..\shared\mhp-run.cmd .\.venv\Scripts\python.exe -m mhp_scout.eval_entry --in cases.jsonl --out results.jsonl --minweb
```

`--model endpoint:model` picks any model the shared model layer supports (Anthropic, Amazon Bedrock, Together AI and others). DeepSeek models: US-based zero-data-retention (ZDR) hosts only, such as Amazon Bedrock, Together AI, Fireworks AI. Never DeepSeek's own API (api.deepseek.com).

## Search: a deliberate design

Scout is not tied to any search vendor. Its model writes the queries, and its own code runs them through a small adapter that speaks to SearXNG, Brave or Tavily. Changing the search service is one setting (`MHP_SEARCH_PROVIDER`) plus a key; no code changes.

- Demo mode (default): live web search through SearXNG, self-hosted on the demo PC. It costs nothing per query and sends no data to a paid search API. That was a deliberate choice for a prototype that runs many test rounds. Scout handles what open metasearch returns: it filters calendar, dictionary, sign-in and home pages, ranks official sources first, reads 30 results per query, and caches searches so reruns do not hammer the search engines.
- Grading mode (`--minweb`): a frozen "mini web" of 31 made-up pages (`shared\datasets\scout\minweb`), searched by a built-in stand-in. It includes junk pages, outdated versions and planted disagreements. Nothing goes to the internet, and the same question always gets the same search results. Scout's reasoning (source choice, quote checking, conflict detection) is graded on its own, whatever any search vendor returns that day.
- Paid search: for a production deployment, set `MHP_SEARCH_PROVIDER=brave` or `tavily` and add the key to the vault. The rest of Scout is unchanged.

## Safeguards

- Reads only public pages; respects robots.txt; never works around logins, paywalls or CAPTCHAs.
- Per-question limits: 12 searches, 10 pages, $0.75, about 3 minutes.
- Every result logs its cost, model and search service. Not legal advice.

Interface details: `..\shared\contracts\scout.md`.
