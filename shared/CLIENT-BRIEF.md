# Client Brief — Meridian Health Partners   [v1 — 2026-12-09]

Owner: Architect. Read by all five agents. Stable facts only; changes are announced in `bulletin/architect.md`.

## 1. The engagement in one paragraph
Meridian Health Partners (MHP) is a fictional nonprofit regional hospital network in South Texas. Its board has funded a 12-week "AI in Operations" pilot, delivered by a consulting team (us). Five workstreams, one per agent, each must show measurable business value, a safe design for healthcare data, and an honest evaluation. The pilot ends with a demo to the COO and Chief Compliance Officer.

## 2. Who MHP is (all fictional)
- 4 hospitals: **Meridian Main** (flagship, 480 beds, San Antonio), **Meridian North** (210 beds), **Meridian Hill Country** (120 beds), **Meridian Coastal** (95 beds, Corpus Christi area).
- 26 outpatient clinics (primary care, cardiology, orthopedics, women's health, imaging), 1 central call center.
- ~9,400 employees, ~1.1M patient visits/year, ~$2.3B annual operating revenue.
- Systems (generic, no real vendor names in outputs): an EHR, a scheduling system, an ERP for accounts payable, a document library (SharePoint-style).
- Payer mix: Medicare 41%, commercial 33%, Medicaid 18%, self-pay/other 8%.

## 3. Sponsors and workstream owners
| Workstream | Agent | MHP business owner (fictional) | Pain today |
|---|---|---|---|
| Policy & SOP answers | Archive | Director of Clinical Operations | Staff can't find the current policy; 3,000+ documents, many versions |
| Patient scheduling line | Concierge | VP Patient Access | Call center hold times; after-hours calls go to voicemail |
| Vendor invoices | Ledger | Controller, Accounts Payable | ~1,800 vendor invoices/week, manual keying, duplicate payments |
| Market & regulatory research | Scout | VP Strategy | Analysts spend days on briefings; sources not traceable |
| AI quality assurance | Proving Ground | Chief Compliance Officer + CIO | No way to prove the AI is right, safe, and stays that way |

## 4. Scenario baselines (FICTIONAL — for framing only)
These are assumptions to frame value, not results. **They may never appear on the portfolio site as achievements.** Only Proving Ground's measured numbers go on the site.
- Archive: staff spend ~12 min average finding a policy answer.
- Concierge: average hold 6.5 min at peak; 22% of after-hours calls abandoned.
- Ledger: ~9 min per invoice keyed manually; ~0.8% duplicate payment rate.
- Scout: ~3 analyst-days per strategy briefing.

## 5. Compliance posture (applies to everyone)
- **No real PHI anywhere.** All patient/staff/vendor data is synthetic and labeled `SYNTHETIC — NOT REAL PHI`.
- **Design as if it were real:** minimum necessary data, redact identifiers from logs, no PHI in prompts that don't need it, retention notes in each README.
- In a real deployment every vendor touching PHI (including the AI API provider) would need a Business Associate Agreement. Say so in docs; don't claim compliance certification.
- **Human in the loop** for anything clinical, financial-approval, or uncertain. The AI recommends; a person approves.
- **No clinical advice.** Any agent hearing an emergency or clinical-judgment question routes to a human or 911 language.

## 6. Shared definitions
- **Citation**: a pointer to a specific passage (document + section/page or URL + quoted span) that by itself supports the claim.
- **Supported claim**: a reader checking only the cited passage would agree with the claim.
- **Escalation**: handing to a human queue with a reason code.
- **Confidence**: a 0–1 score the agent produces for each output field or answer, with a stated threshold for human review.
- **Contract**: the command + input/output format by which Proving Ground (and the site demo) calls an agent.

## 7. Tone
Outputs MHP staff see: plain, calm, professional, short. No hype, no emoji. Patient-facing voice: warm, brief, one question at a time.

## 8. Scope boundaries for the whole pilot
In: the five workstreams above, synthetic data, local runs on Alex's PC (RTX 4090) plus Claude API, live demo capability.
Out: real EHR integration, real patient data, production deployment, billing/claims adjudication, clinical decision support.

## 9. Open items for Alex
- Confirm the facility names and numbers above (or edit freely; they're invented).
