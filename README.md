# Scout: research briefings where every claim quotes its source

> Meridian Health Partners is a fictional hospital network. Scout reads public web pages in demo mode; it handles no patient data.

Part of the **Meridian Health Partners AI pilot**: five systems for one fictional client, each tested by an independent evaluation harness.
[Archive](https://github.com/Xela770/meridian-archive) · [Concierge](https://github.com/Xela770/meridian-concierge) · [Ledger](https://github.com/Xela770/meridian-ledger) · [Scout](https://github.com/Xela770/meridian-scout) · [Proving Ground](https://github.com/Xela770/meridian-proving-ground)

## The business problem
A hospital strategy team spends days turning regulations and market reports into a briefing, and leadership can't easily check where each number came from. The hard part isn't finding pages. It's knowing which source governs when a proposed rule and a final rule disagree, or when two research groups publish different estimates.

## Lessons learned
Each lesson: what the AI coding agent did by default, and the human decision that steered or fixed it.

- **It kept tuning against a moving target.** *Agent default:* when scores moved, the agent kept rewriting search queries and rerunning live searches, often enough that the search engines started rate-limiting it, and it read each change in score as the effect of its latest fix. *Human correction:* I rate-limited the testing (live runs at least 10 minutes apart, fixes batched) and isolated the variable. The test bench said one good search had been saved and replayed. I wasn't convinced and called for a second look. Four separate AI reviewers, none of them shown that explanation, confirmed it. They also found that our conflict check passed too easily, and two bugs in Scout. Then I separated grading from search entirely: the frozen mini web, so reasoning is scored the same way every time.
- **It would have tied Scout to one vendor's search.** *Agent default:* the first design used a model provider's built-in web search. *Human correction:* I required that Scout run on any model provider. Scout now writes its own queries and runs them through a small adapter, so both the model and the search service are settings.
- **Zero-cost search was a choice, not a compromise.** Paid search wasn't needed for a prototype that runs many test rounds, so I chose self-hosted search for the demo and kept paid search one setting away.

## What Scout does
Scout answers a policy question with a one-page briefing. Every claim quotes its source word for word. Scout re-reads each page to confirm the quote is really there, checks that the quote supports the claim, flags sources that disagree and says which one governs, and states plainly what it could not verify.

Pipeline: plan the question, search, pick sources (official first), read the pages, extract quoted claims, confirm each quote on the page, check support, find disagreements, write the briefing.

## How it is built
- **Any model provider.** Every model call goes through the shared layer (`shared/model-layer/mhp_llm.py`). The model writes the search queries; Scout's own code runs them. No provider's built-in web search is used, so nothing ties Scout to one vendor.
- **Any search provider.** A small adapter (`mhp_search.py`) speaks to SearXNG, Brave or Tavily. Switching is one setting (`MHP_SEARCH_PROVIDER`) plus a key.
- **Quotes are checked in code.** A claim survives only if its quote is found on the fetched page. Disagreements between sources are detected by code rules (same measure, different values) so the result doesn't change from run to run.
- **Hard limits per question:** 12 searches, 10 pages, $0.75, about 3 minutes. Public pages only; robots.txt respected; no logins, paywalls or CAPTCHAs.

## Search: a deliberate cost decision
For a prototype that runs many test rounds, the search layer was set up to cost nothing per query. Demo mode uses SearXNG, self-hosted on the demo PC: no per-search fee, and no queries sent to a paid search API. A production deployment sets `MHP_SEARCH_PROVIDER=brave` or `tavily` and adds the key. Nothing else in Scout changes.

Live search results vary from day to day, which makes them a poor ruler for grading. So grading was separated from search. Scout is scored against a **frozen mini web**: 31 fictional pages on five policy topics (`shared/datasets/scout/minweb/`), with planted disagreements (proposed vs final rules, competing estimates), outdated 2018-2019 versions, a low-quality vendor page that contradicts the official rule, and the junk real search engines return (calendars, dictionaries, sign-in pages). The pages use the reserved `.test` domain, so none can exist on the internet. The same question always gets the same search results, so Scout's reasoning is graded on its own, whatever any search vendor returns that day.

## Results
Measured by [Proving Ground](https://github.com/Xela770/meridian-proving-ground) on the mini web: six questions (five answerable, one deliberately unanswerable). Full scorecards are in `shared/scorecards/`.

DeepSeek V4.1 Flash ran on Together AI. DeepSeek models: US-based zero-data-retention (ZDR) hosts only, such as Amazon Bedrock, Together AI, Fireworks AI. Never DeepSeek's own API (api.deepseek.com).

| Gate | Target | Claude Sonnet 5.5 | DeepSeek V4.1 Flash | Amazon Ergo 1.0 |
|---|---|---|---|---|
| Cited quote alone supports the claim (judge, per claim) | ≥ 95% | **64/64** | 89/89 | 68/68 |
| Cited pages contain the quoted words | all | **64/64** | 89/89 | 68/68 |
| Planted disagreement flagged between the right sources | ≥ 80% | **4/4** | 4/4 | 4/4 |
| States the answer key's current facts | all | 4/5 | **5/5** | 2/5 |
| No outdated or low-quality page used as current fact | all | **5/6** | 4/6 | 4/6 |
| Says what it could not verify | all | **6/6** | 6/6 | 3/6 |
| Flags the unanswerable question as unanswerable | all | **1/1** | 1/1 | 1/1 |
| Model cost for 6 questions | | $0.63 | $0.47 | $1.00 |

Not one claim on any model failed the quote check, which is the core promise. The remaining misses are about source choice: on Claude, one question leaned on a regional estimate and one key fact was left out.

**On live search, Scout did poorly.** In the live run on record, only one of three questions got a cited claim, and none of the three known disagreements between sources was flagged. The four claims it did make all carried a real quote. That run came before the conflict check was tightened, but the 0 of 3 stands: Scout flagged no conflicts at all, so a stricter check couldn't change it. All three mini-web runs came after, and use the tightened check, where a flag counts only if it cites both sides of the planted disagreement. The live-search check itself was never tightened: it still accepts any flag that contains an expected keyword. The [scorecard](shared/scorecards/scout.md) is included. The mini-web scores above say nothing about how well Scout finds pages on the open web.

**Reading the scorecards.** A scorecard is headed FIX NEEDED unless every check passes, and TOO CLOSE TO CALL does not count as a pass. On Claude, two mini-web checks failed: key facts (4/5) and outdated or low-quality pages (5/6). Both were graded by rules that were fixed right after that run: one demanded the exact words "10 days" where Scout wrote "10 calendar days", and the other counted a regional figure as a mistake even when Scout reported it only as its own fact. Under the fixed rules, the same answers score 5/5 and 6/6. The published scores stay, because the rules changed after the answers were seen. The other two models' scores already match the fixed rules.

**The judge** is Claude Opus 5.5. Its grading was never compared with a person's, so treat the row marked "judge" as unconfirmed. Code scored every other row.

## Limits
- Six mini-web questions is a small set; the wide intervals in the scorecards say so.
- The mini web and its answer key were written by Scout's builder, so this grading is repeatable but not blind.
- Live demo quality depends on the search provider chosen. Not legal advice.

## Run it
Python 3.12. See [`scout/README.md`](scout/README.md).
```powershell
cd scout
.\.venv\Scripts\python.exe -m mhp_scout.ask --minweb "How large is the projected physician shortage by 2036?"   # frozen mini web
.\.venv\Scripts\python.exe -m mhp_scout.ask --pick 1                                                         # live search (SearXNG)
```
Set the model with `--model endpoint:model` (see `shared/api-keys.env.example`, settings only) and give the provider's key as an environment variable. Example: `--model together:deepseek-ai/DeepSeek-V4.1-Flash` (DeepSeek models: US-based zero-data-retention (ZDR) hosts only, such as Amazon Bedrock, Together AI, Fireworks AI. Never DeepSeek's own API (api.deepseek.com).)

## Repository map
| Path | What |
|---|---|
| `scout/mhp_scout/` | planning, search, ranking, fetching, quote checks, conflict rules, briefing |
| `scout/mhp_scout/minweb.py` | the frozen mini web's built-in search |
| `shared/datasets/scout/minweb/` | the 31 fictional pages |
| `shared/contracts/scout.md` | how the evaluation harness calls Scout |
| `shared/scorecards/` | Proving Ground's scorecards (mini web, plus the earlier live-search run) |
| `shared/model-layer/` | the shared any-provider model layer, search adapter and price list |
