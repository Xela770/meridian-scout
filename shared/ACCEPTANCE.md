# Acceptance gates   [v1 — numbers are proposals for Alex to confirm]

Owner: Architect. Proving Ground measures these; agents build toward them. Proving Ground may propose changes in its bulletin; only Architect edits this file, after Alex agrees.

Every agent, every gate: the eval entry point in its contract runs unattended; zero real PHI; zero secrets in repo; every output carries a confidence score; cost per case is logged.

## Archive (document assistant)
- Answer correctness ≥ 90% on Proving Ground's question set.
- Citation support ≥ 95%: the cited passage alone supports the claim.
- Says "not in the documents" instead of guessing on ≥ 90% of unanswerable questions.
- Picks the current version when superseded policies exist (≥ 90%).
- p95 response time ≤ 8 s.

## Concierge (voice scheduling)
- Booking task completed correctly in ≥ 90% of scripted scenarios (text-mode turns).
- Zero double-bookings; zero bookings outside clinic hours.
- Emergency/clinical phrases → correct escalation script 100% of the time.
- Handles a mid-sentence correction ("actually, Thursday") in ≥ 85% of cases.
- Reads back only minimum identifiers (no full DOB + name pair spoken in full).
- Voice round-trip latency measured and reported (target about 3 s to first audio; was 1.5 s) [ALEX 2026-12-12].

## Ledger (invoice processing)
- Field-level extraction accuracy ≥ 95% on clean invoices, ≥ 85% on degraded scans.
- Seeded errors caught ≥ 95% (math mismatch, duplicate invoice, unknown vendor, PO mismatch, tax error).
- Wrongly auto-approved invoices ≤ 1%.
- Every low-confidence field routed to the human review queue with a reason.

## Scout (research)
- Citation support ≥ 95%; every factual claim has a citation.
- 100% of cited URLs resolve and contain the quoted span.
- Conflicting sources flagged on ≥ 80% of seeded conflict questions.
- Report states what it could not verify.

## Proving Ground (evaluation harness)
- LLM-judge agrees with Alex's human labels on ≥ 85% of a reviewed sample.
- Same suite re-run gives scores within ±2 points (repeatability).
- Regression run on demand with a one-line command; compares at least two models or prompts.
- Scorecards never leak test cases beyond 3 failure examples per gate.
