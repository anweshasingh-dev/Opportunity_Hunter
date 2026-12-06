# Delivery Plan and Task Backlog

## 1. Current status

- [x] Select Opportunity Hunter concept.
- [x] Extract product intent and safeguards from the reference PDF.
- [x] Review available sponsor perks and likely relevance.
- [x] Define product, architecture, design, rules and delivery plan.
- [x] User authorized implementation of models, fixtures, persistence and eligibility.
- [x] Expand categories to internships, jobs, research conferences and learning opportunities alongside scholarships, hackathons, fellowships, grants and competitions.
- [x] Implement the modular data and eligibility foundation.

### Current milestone delivered

- [x] Pydantic models with strict field validation and evidence verification.
- [x] General applicant profile rather than a student-only schema.
- [x] 24 synthetic opportunities spanning all nine categories.
- [x] SQLite migrations and separate repositories.
- [x] Immutable profile versions and source snapshots.
- [x] Canonical URL duplicate prevention and idempotent bookmarks.
- [x] Four-state eligibility and separate application availability.
- [x] Criterion-level explanations with profile/source evidence.
- [x] CLI demonstration, expected scenario outcomes and automated tests.
- [x] Build Profile, Discover, opportunity detail, Saved and Activity screens.
- [x] Persist profile edits and bookmarks; preserve session drafts and filters.
- [x] Add UI workflows and check the running app at desktop/phone widths.
- [x] Implement deterministic transparent ranking.
- [x] Implement a bounded, auditable demo-catalog refresh controller over fixtures.
- [x] Add a Gemini-backed, evidence-checked preview for one approved official page.
- [x] Add reviewed catalog import, source/rule provenance, deterministic normalization and restart persistence.
- [x] Resolve repository-wide type-check findings; full ty check passes.
- [x] Implement one profile-informed, verified live-discovery path through a replaceable search adapter.
- [x] Separate eligible/open recommendations from needs-review, ineligible and closed/stale records.
- [x] Add persistent application workspaces and deterministic requirement checklists.
- [x] Add verified-fact drafting, claim blocking, revision history and local approval.
- [x] Add quote-backed document extraction, confirmed preferences and reviewed email import.
- [x] Add downloadable calendar files and approval-gated reminder proposals.
- [x] Add optional signed n8n reminder delivery with no automatic retries.
- [x] Verify an n8n demo workflow that deduplicates approved reminders, creates a demo Google Calendar event and sends one demo Gmail message.

Current date: **5 December 2026**

Submission deadline: **6 December 2026, 11:59 pm IST**  
Practical strategy: protect the final day for video, README and submission.

## 2. Priority labels

- **P0:** Required for a valid, convincing submission.
- **P1:** Important if P0 is stable.
- **P2:** Stretch; cut first.
- **Gate:** Must pass before the next phase.

## 3. Pre-coding decisions

- [x] **P0** Use students, researchers and professionals as the product audience; start with a synthetic Indian undergraduate demo.
- [x] **P0** Confirm expanded opportunity categories with the user.
- [x] **P0** Select Gemini for the extraction preview with a default $0.03 estimated token-cost limit per request.
- [x] **P0** Select the first live-search provider; default to Olostep if its account access and result quality pass a small spike.
- [x] **P0** Choose the MIT open-source license.
- [x] **P0** Use a reliable local demo; deployment is optional and cut from the submission-critical path.
- [ ] **P1** Decide whether to pursue the Olostep sponsor prize.
- [ ] **P2** Decide whether a separate API is worth the Keploy testing path.

Recommended defaults: use a local demo, fixture fallback, one model provider, one replaceable live-search adapter, no separate API and no deployment until the video is safe. Use a cached or replayable verified run if the provider is unreliable during recording.

## 4. Credit actions with deadlines

- [x] **P0 — before 6 Dec:** Test Olostep with bounded calls and preserve the fixture/approved-seed fallback; stop further credit use before recording.
- [x] **P0 — before 6 Dec:** Skip Crustdata for the hackathon submission and preserve scope.
- [ ] **P1 — before 9 Dec:** Redeem n8n Cloud Pro if using a new subscription.
- [ ] **P1:** Claim Bitsbee Ops if mobile build-task/approval tracking is useful.
- [ ] **P1:** If targeting the Keploy badge, ensure every teammate completes the required GitHub verification.
- [ ] **P2:** Claim Hooks Pro for launch content after the demo is stable.
- [ ] **P2:** Claim Bitsbee Tree Pro for a portfolio page after submission assets exist.
- [ ] **Skip:** Cyberwave unless the product direction genuinely changes to physical AI.

## 5. Eight-day implementation plan

### Day 1 — 29 Nov: project and vertical-slice spike

- [x] **P0** Initialize Git.
- [ ] **P0** Add license.
- [x] **P0** Create pyproject.toml and lock the minimum dependencies.
- [x] **P0** Create modular domain/application/infrastructure, test and fixture structure.
- [x] **P0** Add local LLM configuration loading, masked secret values and sanitized provider errors.
- [x] **P0** Create one synthetic profile and 24 opportunity fixtures.
- [x] **P0** Prove one CLI slice: load profile → evaluate criteria → save results.
- [ ] **P0** Add basic lint, format and test commands.

**Gate:** A clean checkout can be set up, tested and launched using documented commands.

### Day 2 — 30 Nov: data model and fixture experience

- [x] **P0** Implement validated schemas for profile, opportunity, criteria and snapshots.
- [x] **P0** Implement SQLite repositories and migrations/schema setup.
- [x] **P0** Add 24 synthetic opportunity fixtures across all categories.
- [ ] **P0** Implement source metadata, freshness and content hashes.
- [x] **P0** Prevent duplicate canonical URLs; cross-source fuzzy deduplication remains future work.
- [x] **P0** Build Profile and Discover pages with core empty/error states.
- [ ] **P0** Unit-test schema rejection, deduplication and freshness.

**Gate:** Fixture mode loads, persists and filters opportunities without network access.

### Day 3 — 1 Dec: personalized live-discovery vertical slice

- [x] **P0** Implement criterion operators and four-state evaluation.
- [x] **P0** Return ineligible on hard failures; keep unknown/ambiguous separate.
- [x] **P0** Implement transparent score components and weights.
- [x] **P0** Build opportunity detail with criterion evidence, source records and separate deadlines.
- [x] **P0** Add eligible, ineligible, unknown and ambiguous evaluation cases.
- [x] **P1** Add rule-set versioning.
- [x] **P0** Generate a small, inspectable query set from confirmed profile goals and facts.
- [x] **P0** Add one search adapter with page, time, cost and result limits.
- [x] **P0** Prefer candidate official pages and preserve query, result and source provenance.
- [x] **P0** Extract a bounded number of candidates and route them through review before import.
- [x] **P0** Deduplicate reviewed candidates against current canonical URLs.
- [x] **P0** Implement live selection for internships, jobs, research conferences and learning; verify the real-provider learning flow. Hackathon/competition live coverage remains deferred.

**Gate:** One confirmed profile can produce source-linked candidates, a reviewed import and an evidence-backed recommendation without pretending the fixture refresh searched the web.

### Day 4 — 2 Dec: application workspace and verified drafting

- [ ] **P0** Implement save/dismiss and workflow states.
- [x] **P0** Create checklist from opportunity requirements.
- [x] **P0** Implement verified fact allowlist.
- [x] **P0** Add provider-neutral structured drafting adapter.
- [x] **P0** Validate draft claims against fact IDs.
- [x] **P0** Build draft review and unsupported-claim UI.
- [x] **P0** Add deterministic no-model fallback.

**Gate:** A draft can be produced without any unsupported factual claim.

### Day 5 — 3 Dec: discovery audit, policy and change recovery

- [x] **P0** Implement bounded observe/plan/act/verify/update loop.
- [x] **P0** Implement typed tools and risk classes.
- [x] **P0** Apply the bounded controller to real search/extraction tools and persist query/result summaries.
- [x] **P0** Implement reminder approval queue and payload hashing.
- [x] **P0** Implement idempotent reminder proposal.
- [ ] **P0** Implement changed-deadline fixture and re-evaluation.
- [x] **P0** Build reminder approval UI; the Activity timeline and agent trace are implemented.
- [x] **P1** Add cost/time/tool-call telemetry.

**Gate:** Unapproved actions cannot execute; changed deadlines update state safely.

### Day 6 — 4 Dec: reminders and optional integrations

- [x] **P0** Add source outage and invalid-output fallback for the selected live-search adapter.
- [x] **P0** Prepare a reminder proposal from an application checklist and deadline.
- [x] **P1** Add a signed n8n webhook for approved reminder delivery.
- [x] **P2** Add demo-only Gmail sending and Calendar creation downstream of the signed, approved and deduplicated n8n receiver.
- [ ] **P2** Add Crustdata only as a clearly separate professional-mode experiment.

**Gate:** Turning off every optional integration still leaves the demo complete.

### Day 7 — 5 Dec: evaluation, reliability and product polish

- [x] **P0** Finish the 12+ labeled evaluation cases; 24 synthetic eligibility scenarios are covered.
- [x] **P0** Run unit, integration, evaluation and end-to-end tests; 193 tests and the full type check pass.
- [x] **P0** Test malicious/unsupported model output and invalid webhook signatures.
- [ ] **P0** Test on the demo laptop and a phone-sized viewport.
- [ ] **P0** Add accessible labels, focus, contrast and status text.
- [x] **P0** Add evaluation summary to README.
- [ ] **P0** Verify all setup commands from a clean environment.
- [x] **P0** Scan the current repository tree and full Git history for secrets and personal data.
- [x] **P1** Add an architecture diagram to README; add redacted screenshots only if they improve the video/submission.
- [ ] **P1** If a real API exists, evaluate Keploy record/replay.

**Gate:** Normal and failure demo scenarios run twice in a row without manual repair.

### Day 8 — 6 Dec: freeze, record and submit

- [x] **P0** Freeze features; fix only submission-blocking defects.
- [ ] **P0** Record 2–3 minute primary demo.
- [ ] **P0** Record or retain a fallback demo.
- [ ] **P0** Finalize README: problem, solution, architecture, setup, tests, evaluation, AI/tools disclosure and limitations.
- [ ] **P0** Verify repository is public.
- [ ] **P0** Verify demo video link in a logged-out/incognito browser.
- [ ] **P0** Optional: finalize short pitch deck.
- [ ] **P0** Submit before 11:59 pm IST; target at least three hours early.
- [ ] **P0** Re-open dashboard and verify saved submission links.

## 6. Backlog by epic

### Epic A — Profile and evidence

- [x] Profile schema and synthetic fixture
- [x] Evidence types and verification states
- [x] Profile editor
- [ ] Missing-fact prompts
- [ ] Local delete/reset

### Epic B — Discovery and provenance

- [x] Fixture source
- [x] Source adapter interface
- [x] Conservative normalization of supported requirement/deadline wording; unresolved wording is retained.
- [x] Persist official URL, retrieval timestamp, content hash and reviewed extraction provenance.
- [ ] Freshness policy
- [ ] Change detector
- [x] Canonical-URL identity and reviewed-import replay protection; fuzzy cross-source deduplication remains future work.
- [ ] Quarantine for invalid records
- [ ] Profile-informed query planner with visible query strategies
- [x] Replaceable live-search adapter, with Olostep as the first candidate
- [ ] Bounded candidate selection and batch review/import
- [x] Recommendation lanes for eligible/open, needs-review, ineligible and closed/stale records

### Epic C — Matching

- [x] Criterion schema
- [x] Hard/soft classification
- [x] Operator library
- [x] Four-state result
- [x] Ranking components
- [x] Evidence explanation
- [x] Evaluation versioning

### Epic D — Application completion

- [x] Save
- [ ] Dismiss with an explicit relevance reason
- [x] Application workspace
- [x] Requirement checklist
- [x] Verified fact allowlist
- [x] Structured draft
- [x] Claim validation
- [x] Revision history
- [x] Reminder proposal

### Epic E — Discovery coordination, safety and operations

- [x] Typed tools
- [x] Bounded loop
- [x] Run budgets
- [ ] Policy engine
- [x] Reminder approval queue
- [x] Reminder payload hash
- [x] Reminder idempotency
- [x] Audit timeline
- [ ] Provider circuit breaker

### Epic F — Evaluation and submission

- [x] Labeled eligibility cases
- [x] Model, eligibility and persistence tests
- [x] SQLite, web-store and UI interaction tests
- [x] Gemini/public-source adapter contracts and reviewed-import transaction tests; future adapters need their own tests.
- [x] End-to-end scenarios, including signed n8n rejection/acceptance and demo Calendar/Gmail actions
- [x] Evaluation report in README and `docs/evaluations/`
- [ ] Accessibility review
- [x] Current-tree and Git-history secret/personal-data scan
- [x] README and architecture diagram
- [ ] Demo storyboard and video
- [ ] Submission verification

## 7. Scope-cut order

If time is short, cut in this order:

1. Crustdata integration.
2. Google integration.
3. n8n integration.
4. Keploy integration.
5. live provider calls during the recorded demo; keep a verified replayable discovery result and fixture fallback.
6. deployment.
7. advanced styling and extra charts.

Never cut:

- official source links and freshness;
- one working, verified profile-to-live-discovery path;
- four-state eligibility;
- verified-fact drafting;
- approval policy;
- changed-deadline recovery;
- tests/evaluation;
- README/setup steps;
- demo video.

## 8. Demo acceptance checklist

- [x] Synthetic profile is visibly labeled.
- [x] The user can inspect the personalized search strategies used for one live discovery run.
- [x] Fixture refresh and live discovery are named and presented as different operations.
- [x] Top match shows official source, retrieval time and criterion evidence.
- [x] At least one ineligible and one ambiguous case are available in the deterministic fixture catalog.
- [x] Draft cites verified profile facts.
- [x] Unsupported claim is blocked.
- [x] Reminder waits for exact approval.
- [ ] Changed deadline produces a visible diff and recalculation.
- [x] Activity timeline shows concise actions and outcomes.
- [x] Network-off/fixture mode still works.
- [x] Evaluation result is visible in README.

## 9. Submission checklist

- [ ] Public GitHub repository
- [x] MIT License
- [x] README with exact setup steps
- [x] Locked dependencies
- [ ] Public short demo video
- [ ] Optional deployed link works
- [ ] Optional pitch deck works
- [x] AI tools, APIs and data sources disclosed
- [x] Open/synthetic data only
- [x] No secrets detected in history or current tree
- [x] No real personal data in the current tracked tree
- [ ] Submit by 6 Dec 2026, 11:59 pm IST

## 10. Later roadmap

Only after the hackathon:

- multi-user authentication and durable hosted database;
- live company/job enrichment adapters (job and internship categories are already supported);
- broader source coverage and source-quality scoring;
- user-authorized document parsing;
- label-filtered n8n Gmail collection into an untrusted candidate buffer;
- separately signed candidate retrieval/acknowledgement with replay protection;
- Email Candidates review queue with deterministic relevance and dismissal;
- official-source comparison before confirmed Discover import;
- later direct Gmail `historyId` sync and app-owned Calendar updates after OAuth/privacy review;
- multilingual experience;
- collaboration and mentor review;
- production monitoring, backups and data export;
- mobile client;
- outcome learning based on user-confirmed application results.

Implementation order and acceptance gates are documented in
`docs/email-candidate-collector.md`. Do not modify the current reminder workflow
or begin application code until the collector contract and synthetic fixtures
are approved.

## Live discovery delivery evidence - 1 December 2026

Delivered the Olostep adapter, approved-source fallback, verified-keyword query planning, five official seed pages, persistent review queue, additive migration 004, unchanged-source suppression, reviewed import reuse and Activity traces. Small real API calls confirmed Olostep access; account credit balance/redemption status was not independently checked.

120 automated tests and the full type check pass. Real-runtime learning search, repeat-run model skipping, explicit import and a two-source fallback scan passed using an isolated database. See docs/evaluations/live-discovery.md. Internship/job/conference controls and routing are implemented; those categories have not yet received the same real-provider extraction check.

## Verified drafting delivery evidence - 2 December 2026

Delivered a verified-fact allowlist, provider-neutral citation-selection contract, bounded Gemini adapter, deterministic no-model fallback, locally rendered prose, unsupported-claim placeholders, persisted revisions and local approval. Migration 006 adds draft persistence. Model output can select IDs only; it cannot author factual prose or submit an application.

140 automated tests and the full type check pass. A real Streamlit agent-API run created and approved a fixture draft using an isolated database with no model call and no server warning. No applications, reminders or external messages were sent.

Next: add changed-deadline recovery and visible diff/re-evaluation for approved reminders, then evaluate the documented Google integrations after the hackathon.

## Automatic approved reminders - 6 December 2026

Added selectable 1/3/7/14-day reminder times, one-time approval that can arm automatic delivery, migration 009, atomic due-reminder claiming and the `opportunity-hunter-reminders` one-shot worker. The host scheduler runs the worker periodically; the existing n8n workflow remains the signed, deduplicated immediate receiver. Automatic delivery never bypasses approval and never retries a failed request on its own.

## Reviewed ingestion and reminder delivery evidence - 3 December 2026

Delivered quote-backed document extraction for text, DOCX, PDFs and images, with optional Tesseract OCR and explicit failure when the binary is absent; confirmed preference drafts that are displayed separately from eligibility; reviewed pasted/`.eml` email import with source evidence, timestamp-aware updates and duplicate prevention; download-only `.ics` deadline files with stable UIDs; local reminder proposals, exact-payload approval/denial/expiry, and optional signed n8n delivery with one manual retry after failure.

Migration 007 adds preferences and migration 008 adds reminders. Email import uses the official page URL as catalog identity and a content hash for the reviewed snapshot; an older received message cannot overwrite a newer one. Reminder approval never sends by itself, n8n failures keep the approval, and no automatic retry exists. The optional n8n demo now creates one Calendar event and sends one Gmail message after signature verification and deduplication. Direct Google OAuth/mailbox import, changed-deadline provider updates and Crustdata remain future work.

193 automated tests and the full repository type check pass. Real OCR requires a system Tesseract installation; the tests use a fake OCR adapter, so scanned-document extraction was not verified against a real binary on this machine. The n8n external-action verification used synthetic payloads and demo-only Google accounts; an invalid signature returned `401`, and one accepted request produced one observed event and one observed email.
