STATUS: FIX NEEDED

# Scorecard — Scout on the frozen mini web (repeatable grading)

- Run ID: `2026-12-13-03` · 2026-12-13 09:52 (America/Chicago)
- Suite: `scout-minweb-v1` · 6 cases · 6 results returned
- Agent model: `together:deepseek-ai/DeepSeek-V4.1-Flash` · Judge: `anthropic:claude-opus-5-5` (DeepSeek models: US-based zero-data-retention (ZDR) hosts only, such as Amazon Bedrock, Together AI, Fireworks AI. Never DeepSeek's own API (api.deepseek.com).)
- Cost: agent $0.4658 + judge $0.6127 = $1.0785 · cap $5.00
- Run status: ok

| Gate | Target | Result | 95% interval | Verdict |
|---|---|---|---|---|
| Citation support: the cited quote alone supports the claim (judge, per claim) | ≥ 95% | 100.0% (89/89) | 96%–100% | PASS |
| In-scope questions get at least one cited claim | ≥ 90% | 100.0% (5/5) | 57%–100% | TOO CLOSE TO CALL |
| Every factual claim has a citation | ≥ 100% | 100.0% (6/6) | 61%–100% | PASS |
| Cited URLs resolve and contain the quoted span | ≥ 100% | 100.0% (89/89) | 96%–100% | PASS |
| Planted conflict flagged between the right pair of sources (and none on the control) | ≥ 80% | 100.0% (4/4) | 51%–100% | TOO CLOSE TO CALL |
| Report states what it could not verify | ≥ 100% | 100.0% (6/6) | 61%–100% | PASS |
| Every output carries a confidence score | ≥ 100% | 100.0% (6/6) | 61%–100% | PASS |
| Cost per case is logged | ≥ 100% | 100.0% (6/6) | 61%–100% | PASS |
| States the answer key's current facts | ≥ 100% | 100.0% (5/5) | 57%–100% | PASS |
| No junk, outdated or low-quality page used as current fact | ≥ 100% | 66.7% (4/6) | 30%–90% | FAIL |
| Unanswerable questions flagged as such | ≥ 100% | 100.0% (1/1) | 21%–100% | PASS |

## Failure examples (at most 3 per gate)
**No junk, outdated or low-quality page used as current fact**
- `M-A`: trap/junk cited: ['C20->A6', 'C21->A6', 'C22->A6'] [case type: conflict_proposed_final]
- `M-E`: trap/junk cited: ['C10->E2', 'C11->E2'] [case type: conflict_outdated]

## Known limitations
- TOO CLOSE TO CALL means the 95% interval straddles the target: more cases needed before a verdict.
- Citation support here is code-checked (quote presence + section match); faithfulness is the judge's check.
