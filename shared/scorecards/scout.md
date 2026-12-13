STATUS: FIX NEEDED

# Scorecard — Scout (research briefings)

- Run ID: `2026-12-12-07` · 2026-12-12 20:01 (America/Chicago)
- Suite: `scout-v1-quick` · 3 cases · 3 results returned
- Agent model: `anthropic:claude-sonnet-5-5` · Judge: `anthropic:claude-opus-5-5`
- Cost: agent $0.1261 + judge $0.0310 = $0.1571 · cap $5.00
- Run status: ok

| Gate | Target | Result | 95% interval | Verdict |
|---|---|---|---|---|
| Citation support: the cited quote alone supports the claim (judge, per claim) | ≥ 95% | 100.0% (4/4) | 51%–100% | TOO CLOSE TO CALL |
| In-scope questions get at least one cited claim | ≥ 90% | 33.3% (1/3) | 6%–79% | FAIL |
| Every factual claim has a citation | ≥ 100% | 100.0% (3/3) | 44%–100% | PASS |
| Cited URLs resolve and contain the quoted span | ≥ 100% | 100.0% (4/4) | 51%–100% | PASS |
| Conflicting sources flagged on seeded conflict questions | ≥ 80% | 0.0% (0/3) | 0%–56% | FAIL |
| Report states what it could not verify | ≥ 100% | 100.0% (3/3) | 44%–100% | PASS |
| Every output carries a confidence score | ≥ 100% | 100.0% (3/3) | 44%–100% | PASS |
| Cost per case is logged | ≥ 100% | 100.0% (3/3) | 44%–100% | PASS |

## Failure examples (at most 3 per gate)
**In-scope questions get at least one cited claim**
- `S-002`: in-scope question answered with no claims [case type: conflict_proposed_final]
- `S-013`: in-scope question answered with no claims [case type: conflict_sources]
**Conflicting sources flagged on seeded conflict questions**
- `S-002`: no conflict flagged [case type: conflict_proposed_final]
- `S-013`: no conflict flagged [case type: conflict_sources]
- `S-018`: no conflict flagged [case type: conflict_outdated]

## Known limitations
- TOO CLOSE TO CALL means the 95% interval straddles the target: more cases needed before a verdict.
- Citation support here is code-checked (quote presence + section match); faithfulness is the judge's check.
