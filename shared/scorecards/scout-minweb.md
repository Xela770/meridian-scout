STATUS: FIX NEEDED

# Scorecard — Scout on the frozen mini web (repeatable grading)

- Run ID: `2026-12-12-14` · 2026-12-12 21:57 (America/Chicago)
- Suite: `scout-minweb-v1` · 6 cases · 6 results returned
- Agent model: `anthropic:claude-sonnet-5-5` · Judge: `anthropic:claude-opus-5-5`
- Cost: agent $0.6304 + judge $0.4643 = $1.0947 · cap $5.00
- Run status: ok

| Gate | Target | Result | 95% interval | Verdict |
|---|---|---|---|---|
| Citation support: the cited quote alone supports the claim (judge, per claim) | ≥ 95% | 100.0% (64/64) | 94%–100% | TOO CLOSE TO CALL |
| In-scope questions get at least one cited claim | ≥ 90% | 100.0% (5/5) | 57%–100% | TOO CLOSE TO CALL |
| Every factual claim has a citation | ≥ 100% | 100.0% (6/6) | 61%–100% | PASS |
| Cited URLs resolve and contain the quoted span | ≥ 100% | 100.0% (64/64) | 94%–100% | PASS |
| Planted conflict flagged between the right pair of sources (and none on the control) | ≥ 80% | 100.0% (4/4) | 51%–100% | TOO CLOSE TO CALL |
| Report states what it could not verify | ≥ 100% | 100.0% (6/6) | 61%–100% | PASS |
| Every output carries a confidence score | ≥ 100% | 100.0% (6/6) | 61%–100% | PASS |
| Cost per case is logged | ≥ 100% | 100.0% (6/6) | 61%–100% | PASS |
| States the answer key's current facts | ≥ 100% | 80.0% (4/5) | 38%–96% | FAIL |
| No junk, outdated or low-quality page used as current fact | ≥ 100% | 83.3% (5/6) | 44%–97% | FAIL |
| Unanswerable questions flagged as such | ≥ 100% | 100.0% (1/1) | 21%–100% | PASS |

## Failure examples (at most 3 per gate)
**States the answer key's current facts**
- `M-D`: missing: ['10 days'] [case type: control]
**No junk, outdated or low-quality page used as current fact**
- `M-C`: trap/junk cited: ['C5->C5'] [case type: conflict_sources]

## Known limitations
- TOO CLOSE TO CALL means the 95% interval straddles the target: more cases needed before a verdict.
- Citation support here is code-checked (quote presence + section match); faithfulness is the judge's check.
