STATUS: FIX NEEDED

# Scorecard — Scout on the frozen mini web (repeatable grading)

- Run ID: `2026-12-13-04` · 2026-12-13 10:02 (America/Chicago)
- Suite: `scout-minweb-v1` · 6 cases · 6 results returned
- Agent model: `ergo:global.amazon.ergo-1.0` · Judge: `anthropic:claude-opus-5-5`
- Cost: agent $0.9959 + judge $0.4884 = $1.4843 · cap $5.00
- Run status: ok

| Gate | Target | Result | 95% interval | Verdict |
|---|---|---|---|---|
| Citation support: the cited quote alone supports the claim (judge, per claim) | ≥ 95% | 100.0% (68/68) | 95%–100% | TOO CLOSE TO CALL |
| In-scope questions get at least one cited claim | ≥ 90% | 100.0% (5/5) | 57%–100% | TOO CLOSE TO CALL |
| Every factual claim has a citation | ≥ 100% | 100.0% (6/6) | 61%–100% | PASS |
| Cited URLs resolve and contain the quoted span | ≥ 100% | 100.0% (68/68) | 95%–100% | PASS |
| Planted conflict flagged between the right pair of sources (and none on the control) | ≥ 80% | 100.0% (4/4) | 51%–100% | TOO CLOSE TO CALL |
| Report states what it could not verify | ≥ 100% | 50.0% (3/6) | 19%–81% | FAIL |
| Every output carries a confidence score | ≥ 100% | 100.0% (6/6) | 61%–100% | PASS |
| Cost per case is logged | ≥ 100% | 100.0% (6/6) | 61%–100% | PASS |
| States the answer key's current facts | ≥ 100% | 40.0% (2/5) | 12%–77% | FAIL |
| No junk, outdated or low-quality page used as current fact | ≥ 100% | 66.7% (4/6) | 30%–90% | FAIL |
| Unanswerable questions flagged as such | ≥ 100% | 100.0% (1/1) | 21%–100% | PASS |

## Failure examples (at most 3 per gate)
**Report states what it could not verify**
- `M-A`: no statement of what could not be verified [case type: conflict_proposed_final]
- `M-C`: no statement of what could not be verified [case type: conflict_sources]
- `M-D`: no statement of what could not be verified [case type: control]
**States the answer key's current facts**
- `M-A`: missing: ['70 percent', '290 million'] [case type: conflict_proposed_final]
- `M-C`: missing: ['86,000', '139,940'] [case type: conflict_sources]
- `M-D`: missing: ['10 days'] [case type: control]
**No junk, outdated or low-quality page used as current fact**
- `M-C`: trap/junk cited: ["['C5'] flagged as a rival in 'National primary-care physician shortage'"] [case type: conflict_sources]
- `M-E`: trap/junk cited: ['C10->E2', 'C11->E2', 'C9->E2'] [case type: conflict_outdated]

## Known limitations
- TOO CLOSE TO CALL means the 95% interval straddles the target: more cases needed before a verdict.
- Citation support here is code-checked (quote presence + section match); faithfulness is the judge's check.
