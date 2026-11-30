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
- [x] Implement a bounded, auditable fixture discovery agent.
- [x] Add a Gemini-backed, evidence-checked preview for one approved official page.
- [ ] Implement broader verified live discovery and reviewed catalog ingestion.
- [ ] Add application checklists, drafting and reminders.

Current date: **28 November 2026**  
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
- [ ] **P0** Decide whether Olostep is live in the demo or an optional refresh.
- [ ] **P0** Choose an open-source license.
- [ ] **P0** Decide local-only versus optional deployment.
- [ ] **P1** Decide whether to pursue the Olostep sponsor prize.
- [ ] **P2** Decide whether a separate API is worth the Keploy testing path.

Recommended defaults: use a local demo, fixture-first data, one model provider, optional Olostep live refresh, no separate API and no deployment until the video is safe.

## 4. Credit actions with deadlines

- [ ] **P0 — before 6 Dec:** Redeem/test Olostep using only a few credits; reserve the rest for the build.
- [ ] **P0 — before 6 Dec:** Claim Crustdata only if future professional mode is likely; credits expire at submission close.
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

### Day 3 — 1 Dec: eligibility and explainable ranking

- [x] **P0** Implement criterion operators and four-state evaluation.
- [x] **P0** Return ineligible on hard failures; keep unknown/ambiguous separate.
- [x] **P0** Implement transparent score components and weights.
- [x] **P0** Build opportunity detail with criterion evidence, source records and separate deadlines.
- [x] **P0** Add eligible, ineligible, unknown and ambiguous evaluation cases.
- [x] **P1** Add rule-set versioning.

**Gate:** Every displayed recommendation explains its hard rules, evidence and score.

### Day 4 — 2 Dec: application workspace and verified drafting

- [ ] **P0** Implement save/dismiss and workflow states.
- [ ] **P0** Create checklist from opportunity requirements.
- [ ] **P0** Implement verified fact allowlist.
- [ ] **P0** Add provider-neutral structured drafting adapter.
- [ ] **P0** Validate draft claims against fact IDs.
- [ ] **P0** Build draft review and unsupported-claim UI.
- [ ] **P0** Add deterministic no-model fallback.

**Gate:** A draft can be produced without any unsupported factual claim.

### Day 5 — 3 Dec: agent loop, policy and change recovery

- [x] **P0** Implement bounded observe/plan/act/verify/update loop.
- [x] **P0** Implement typed tools and risk classes.
- [ ] **P0** Implement approval queue and payload hashing.
- [ ] **P0** Implement idempotent reminder proposal.
- [ ] **P0** Implement changed-deadline fixture and re-evaluation.
- [ ] **P0** Build approval UI; the Activity timeline and agent trace are implemented.
- [x] **P1** Add cost/time/tool-call telemetry.

**Gate:** Unapproved actions cannot execute; changed deadlines update state safely.

### Day 6 — 4 Dec: live adapter and integrations

- [ ] **P1** Add Olostep adapter with allowlist, budgets, timeouts and provenance.
- [ ] **P1** Test one official public opportunity page.
- [ ] **P1** Add source outage and invalid-output fallback.
- [ ] **P1** If core is stable, add n8n signed webhook for a reminder workflow.
- [ ] **P2** Add Google draft/calendar integration only if approval and idempotency tests already pass.
- [ ] **P2** Add Crustdata only as a clearly separate professional-mode experiment.

**Gate:** Turning off every optional integration still leaves the demo complete.

### Day 7 — 5 Dec: evaluation, reliability and product polish

- [ ] **P0** Finish the 12+ labeled evaluation cases.
- [ ] **P0** Run unit, integration, evaluation and end-to-end tests.
- [ ] **P0** Test malicious source content and invalid model output.
- [ ] **P0** Test on the demo laptop and a phone-sized viewport.
- [ ] **P0** Add accessible labels, focus, contrast and status text.
- [ ] **P0** Add evaluation summary to README.
- [ ] **P0** Verify all setup commands from a clean environment.
- [ ] **P0** Scan repository for secrets and personal data.
- [ ] **P1** Add architecture diagram and screenshots.
- [ ] **P1** If a real API exists, evaluate Keploy record/replay.

**Gate:** Normal and failure demo scenarios run twice in a row without manual repair.

### Day 8 — 6 Dec: freeze, record and submit

- [ ] **P0** Freeze features; fix only submission-blocking defects.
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
- [ ] Opportunity normalization
- [ ] Official-source metadata
- [ ] Freshness policy
- [ ] Change detector
- [ ] Duplicate detector
- [ ] Quarantine for invalid records
- [ ] Optional Olostep adapter

### Epic C — Matching

- [x] Criterion schema
- [x] Hard/soft classification
- [x] Operator library
- [x] Four-state result
- [x] Ranking components
- [x] Evidence explanation
- [x] Evaluation versioning

### Epic D — Application completion

- [ ] Save/dismiss
- [ ] Application workspace
- [ ] Requirement checklist
- [ ] Verified fact allowlist
- [ ] Structured draft
- [ ] Claim validation
- [ ] Revision history
- [ ] Reminder proposal

### Epic E — Agent safety and operations

- [x] Typed tools
- [x] Bounded loop
- [x] Run budgets
- [ ] Policy engine
- [ ] Approval queue
- [ ] Payload hash
- [ ] Idempotency
- [x] Audit timeline
- [ ] Provider circuit breaker

### Epic F — Evaluation and submission

- [x] Labeled eligibility cases
- [x] Model, eligibility and persistence tests
- [x] SQLite, web-store and UI interaction tests
- [ ] External adapter contract tests
- [ ] End-to-end scenarios
- [ ] Evaluation report
- [ ] Accessibility review
- [ ] Secret/personal-data scan
- [ ] README and diagrams
- [ ] Demo storyboard and video
- [ ] Submission verification

## 7. Scope-cut order

If time is short, cut in this order:

1. Crustdata integration.
2. Google integration.
3. n8n integration.
4. Keploy integration.
5. live Olostep in the recorded demo; keep the adapter/fixtures.
6. deployment.
7. advanced styling and extra charts.

Never cut:

- official source links and freshness;
- four-state eligibility;
- verified-fact drafting;
- approval policy;
- changed-deadline recovery;
- tests/evaluation;
- README/setup steps;
- demo video.

## 8. Demo acceptance checklist

- [ ] Synthetic profile is visibly labeled.
- [ ] Top match shows official source, retrieval time and criterion evidence.
- [ ] At least one ineligible and one ambiguous case are shown.
- [ ] Draft cites verified profile facts.
- [ ] Unsupported claim is blocked.
- [ ] Reminder waits for exact approval.
- [ ] Changed deadline produces a visible diff and recalculation.
- [ ] Activity timeline shows concise actions and outcomes.
- [ ] Network-off/fixture mode still works.
- [ ] Evaluation result is visible.

## 9. Submission checklist

- [ ] Public GitHub repository
- [ ] License
- [ ] README with exact setup steps
- [ ] Locked dependencies
- [ ] Public short demo video
- [ ] Optional deployed link works
- [ ] Optional pitch deck works
- [ ] AI tools, APIs and data sources disclosed
- [ ] Open/synthetic data only
- [ ] No secrets in history or current tree
- [ ] No real personal data
- [ ] Submit by 6 Dec 2026, 11:59 pm IST

## 10. Later roadmap

Only after the hackathon:

- multi-user authentication and durable hosted database;
- live company/job enrichment adapters (job and internship categories are already supported);
- broader source coverage and source-quality scoring;
- user-authorized document parsing;
- richer Gmail/Calendar workflow;
- multilingual experience;
- collaboration and mentor review;
- production monitoring, backups and data export;
- mobile client;
- outcome learning based on user-confirmed application results.
