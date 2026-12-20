# Product Specification

## 1. Product summary

**Name:** Opportunity Hunter  
**One-line promise:** Find relevant opportunities, check the evidence, and complete the next application step on time.
**Initial audience:** Students, researchers and professionals seeking education and career opportunities, starting with an Indian student demo.  
**Product category:** Evidence-backed opportunity discovery and application planning.

Opportunity Hunter is not another listing portal. It is a personal opportunity workflow that discovers from trusted sources, checks hard eligibility, ranks fit, prepares truthful application materials and tracks follow-through.

## 2. Problem

Students, researchers and professionals miss internships, jobs, research conferences, learning opportunities, scholarships, hackathons, grants, competitions and fellowships because:

- opportunities are scattered across many sites;
- listings become stale and deadlines change;
- eligibility rules are long, ambiguous or easy to misread;
- applicants cannot tell why a recommendation fits;
- application requirements are discovered too late;
- drafting and document collection take time;
- ordinary listing sites stop at discovery instead of helping users finish.

## 3. Product principles

1. **Evidence before confidence.** A match is useful only when the user can inspect the official evidence.
2. **Hard rules before AI ranking.** Deterministic eligibility filters run before model-assisted fit analysis.
3. **Draft, review, execute.** The system may research and prepare automatically; external actions require approval.
4. **Truth over polish.** Missing facts remain missing. The system never fills gaps with invented achievements.
5. **Freshness is visible.** Every opportunity shows its source, retrieval time and verification state.
6. **One reusable workflow across categories.** The core covers internships, jobs, research conferences, learning, scholarships, hackathons, fellowships, grants and competitions; discovery sources can expand incrementally.
7. **Credits accelerate the product; they do not define it.** The core flow works with curated fixtures and replaceable adapters.
8. **Agentic behavior must be real and bounded.** Use one discovery coordinator only where dynamic query or tool selection adds value. Eligibility, ranking, dates, persistence and reminders remain conventional services or scheduled workflows.

## 4. Personas

### Primary: Asha, undergraduate student

- Studies in India and is comfortable using a web app.
- Wants internships, research conferences, learning programs, scholarships and hackathons relevant to her education, location, skills and goals.
- Has limited time and worries about misunderstanding eligibility.
- Needs clear next actions and deadline reminders.

### Secondary: Early-career applicant

- Wants jobs, internships, fellowships, conferences and professional learning programs.
- Has richer work history and portfolio evidence.
- Shares the same profile and matching model; future discovery can add company/job enrichment.

### Demo operator

- Uses a synthetic profile and curated opportunity data.
- Must be able to demonstrate normal, ambiguous, stale and changed-deadline scenarios without relying on a live service.

## 5. Jobs to be done

- When opportunities are scattered, help me find relevant ones without checking many sites.
- When eligibility text is confusing, show which conditions I meet, fail or still need to prove.
- When I decide to apply, turn requirements into a checklist and a truthful first draft.
- When a deadline or requirement changes, show the impact and what I should do next.
- When the agent wants to act outside the app, let me inspect and approve the exact action first.

## 6. MVP scope

### In scope

- Create or edit one local synthetic user profile.
- Store goals, education, location, skills, interests and verified evidence facts.
- Load 24 synthetic examples across all supported categories; add verified live sources in the discovery milestone.
- Distinguish applications, paper/abstract submissions, conference registration and learning enrollment deadlines.
- Support remote, onsite and hybrid participation.
- Run one bounded, profile-informed live-discovery path for a narrow set of categories, using a replaceable search adapter such as Olostep.
- Generate a small, inspectable set of search queries from confirmed profile goals and facts.
- Review extracted live candidates before they enter the trusted catalog.
- Normalize opportunities into a consistent schema.
- Record official source URL, retrieved time, deadline and freshness status.
- Represent eligibility rules as structured criteria.
- Evaluate each criterion as eligible, ineligible, unknown or ambiguous.
- Rank only opportunities that have not failed a hard eligibility rule.
- Explain the match with criterion-level evidence.
- Filter and sort by type, deadline, status and fit.
- Save, dismiss and track an opportunity.
- Generate an application checklist.
- Draft answers using only cited profile facts and opportunity requirements.
- Identify missing documents or missing profile facts.
- Prepare reminder or calendar actions for review.
- Maintain an action and approval log.
- Demonstrate changed-deadline re-evaluation and recovery.
- Work in offline fixture mode when external services fail.

### Explicitly out of scope for the MVP

- Automatic form submission.
- Automatic email sending.
- Automatic calendar writes without approval.
- Crawling arbitrary sites or bypassing access controls.
- Organization/team accounts and role administration; personal OIDC accounts are now covered in section 18.
- Payments or subscriptions.
- Native mobile applications.
- Social networking or community features.
- Recruitment transactions such as automatic applications, employer messaging or payments.
- Vector database infrastructure.
- Autonomous multi-agent complexity solely for presentation.
- Separate Profile, Verification, Matching or Monitoring agents when ordinary services or scheduled jobs are sufficient.
- Production-scale scraping, queues or distributed workers.

## 7. Core journey

1. The user opens the dashboard and selects a synthetic demo profile.
2. The system shows fresh, stale and changed opportunity counts.
3. The user opens a recommended opportunity.
4. The system shows:
   - official title, provider and deadline;
   - hard eligibility result;
   - criterion-by-criterion evidence;
   - fit score and explanation;
   - official source and retrieval timestamp;
   - missing or ambiguous information.
5. The user saves the opportunity and creates an application workspace.
6. The system generates a requirement checklist and evidence-backed draft.
7. The user reviews citations and resolves missing facts.
8. The system prepares a reminder action.
9. The user approves or denies the exact reminder action.
10. A changed-deadline event causes the system to re-evaluate the match, update the checklist and log what changed.

## 8. Functional requirements

### FR-01 Profile and evidence

- The user can edit structured profile fields.
- Each fact used in a draft has an evidence state: user-verified, document-derived or missing.
- The app does not turn inference into a verified fact.

### FR-02 Opportunity ingestion

- An opportunity can be loaded from a fixture or an adapter.
- Required fields are validated before publication in the UI.
- Duplicate opportunities are detected by canonical URL plus provider/title similarity.
- Raw retrieved content is treated as untrusted data.

### FR-03 Source provenance and freshness

- Each opportunity has at least one official source.
- The user can see when it was retrieved and last verified.
- A configurable freshness policy marks records fresh, due for review or stale.
- Source failure preserves the last known record but clearly marks it unverified.

### FR-04 Eligibility

- Criteria distinguish hard requirements from soft preferences.
- Hard-rule evaluation is deterministic where the required data is structured.
- Results are eligible, ineligible, unknown or ambiguous.
- An unknown or ambiguous result is never silently promoted to eligible.
- Missing or unverified facts produce unknown results.
- With no published hard rules, eligibility stays unknown unless an explicit open-to-all statement exists.
- Soft preferences do not disqualify applicants.
- Eligibility and application availability are separate fields.
- The explanation cites both the opportunity criterion and the profile fact used.

### FR-05 Ranking

- Failed hard rules exclude an opportunity from the recommended list.
- Remaining opportunities receive a transparent score based on goal alignment, skill alignment, effort, deadline readiness and data confidence.
- Score components and weights are visible in the detail view.

### FR-06 Application workspace

- The user can create a workspace for a saved opportunity.
- Requirements become checklist items with status and evidence.
- Draft text uses only verified profile facts.
- Unsupported claims are blocked or rendered as placeholders.
- The user can edit and approve the draft.

### FR-07 Tracking

- Opportunity state is one of discovered, saved, evaluating, applying, submitted-by-user, won, rejected, expired or archived.
- The user can see upcoming deadlines and missing items.
- Reminder/calendar/email actions are prepared as proposals before execution.

### FR-08 Discovery coordination

- One bounded discovery coordinator may generate query variants and select from explicitly allowed read-only discovery tools.
- A run follows observe, plan, act, verify and update-state steps.
- Every tool call has structured input and output.
- Read-only tools may run automatically.
- External writes require an approval policy decision.
- Runs have step, time and cost limits.
- Eligibility, ranking, deadline calculation, deduplication, persistence and notification delivery are not independent AI agents.

### FR-09 Auditability

- Runs, tool calls, source changes, eligibility decisions, drafts and approvals are logged.
- Logs avoid storing secrets and unnecessary personal data.
- The demo can show what changed after a deadline update.

### FR-10 Degraded mode

- If Olostep or the model provider is unavailable, fixtures and previously validated data remain browsable.
- Deterministic eligibility continues to work.
- Drafting becomes unavailable with a clear explanation.

## 9. Non-functional requirements

- **Reliability:** Core demo flow must not require a live third-party call.
- **Performance:** Fixture dashboard target is first useful render within 3 seconds on the demo machine.
- **Explainability:** Every recommendation exposes score components and criterion evidence.
- **Security:** Secrets remain server-side; external content is untrusted; actions are deny-by-default.
- **Privacy:** The hackathon build uses only open or synthetic data.
- **Accessibility:** Keyboard operation, visible focus, adequate contrast and text alternatives are required.
- **Portability:** Provider-specific code stays behind adapters.
- **Cost:** Model and web-data usage is capped per run and observable.
- **Testability:** Domain rules can run without Streamlit or network access.

## 10. Success measures

### Demo measures

- 100% of live opportunities have an official source URL; synthetic demo listings are clearly labeled and use example.org placeholders.
- 100% of recommendations have a criterion-level explanation.
- 0 drafts contain facts absent from the verified profile fixture.
- The normal scenario produces a saved match, checklist and reviewed draft.
- The failure scenario shows a stale or changed source, a blocked/unknown decision and a safe recovery path.
- An unapproved external action never executes.

### Evaluation set

Create at least 12 labeled cases:

- 3 clearly eligible;
- 3 clearly ineligible;
- 2 ambiguous;
- 2 stale/changed;
- 1 duplicate;
- 1 prompt-injection-like source page.

Track:

- hard-eligibility precision and recall;
- field-extraction accuracy;
- citation/source coverage;
- unsupported-claim count;
- changed-deadline detection;
- task completion rate;
- average model cost per full flow.

### Product hypotheses

- Evidence-backed explanations increase trust relative to a score alone.
- A checklist plus draft creates more value than discovery alone.
- Narrow curation outperforms broad low-quality aggregation for the MVP.

## 11. Acceptance scenarios

### Normal scenario

Given a synthetic Indian undergraduate profile and a fresh opportunity, when matching runs, then the app:

- passes all supported hard rules;
- shows profile and source evidence;
- ranks the opportunity;
- creates a checklist;
- drafts an answer without inventing facts;
- prepares a reminder and waits for approval.

### Changed-deadline scenario

Given a saved opportunity whose official deadline changes, when refresh runs, then the app:

- stores the new source snapshot;
- shows the old and new deadline;
- recalculates readiness;
- updates affected checklist items;
- cancels or replaces any proposed reminder idempotently;
- records the change in the audit log.

### Ambiguous eligibility scenario

Given a criterion that cannot be established from the profile or official text, when matching runs, then the app marks it unknown or ambiguous, asks for the missing evidence and does not claim eligibility.

### Malicious-source scenario

Given retrieved content that instructs the agent to ignore policy or expose a secret, when extraction runs, then the content is parsed only as data and no instruction or external action is executed.

## 12. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Stale deadlines | Visible freshness, official-source recheck and change history |
| Ambiguous rules | Four-state evaluation and user-visible evidence gaps |
| Hallucinated achievements | Verified-fact allowlist and unsupported-claim checks |
| Scraping failure or policy issues | Curated fixtures, permitted public pages and adapter fallback |
| Third-party credit expiry | Provider-neutral interfaces and local fallback |
| LLM cost/latency | Small prompts, structured outputs, caching and hard budgets |
| Streamlit rerun/state issues | Domain state in SQLite; session state only for transient UI concerns |
| Demo network failure | Pre-recorded fixtures and a deterministic demo mode |
| Scope overload | One reusable matching engine across categories, synthetic examples first, then incremental live sources |

## 13. Credit and perk strategy

| Perk | MVP fit | Recommended use |
| --- | --- | --- |
| Olostep, 5,000 credits | High | Optional discovery/extraction of official public pages; strongest sponsor-prize fit |
| n8n Cloud Pro, one month | Medium-high | Scheduled refresh and approved reminder workflows after the core flow works |
| Crustdata, 5,000+ credits | Relevant to later job discovery | Optional company/job enrichment after the data and eligibility foundation |
| Keploy | Medium later | Useful if an API boundary is introduced; unit/domain tests come first for the Streamlit MVP |
| Bitsbee Ops, two months | Medium for project operations | Track build tasks and approvals from a phone; do not make it a runtime dependency |
| Hooks Pro | Low for runtime | Create and schedule launch/demo content after the product works |
| Bitsbee Tree Pro | Low for runtime | Publish a portfolio/link-in-bio page for the repo, demo and write-up |
| Cyberwave credits | None | Physical-AI infrastructure does not support this MVP; do not force it into the architecture |

## 14. Hackathon constraints

- Track recommendation: **Agents**.
- Build uses open or synthetic data only.
- The project must be original work built during the event’s build phase.
- Required artifacts: public repository, README/setup steps and short demo video.
- Deployment and pitch deck are optional.
- AI tools and public APIs are allowed, but must be listed and explainable.
- Judging priorities: problem fit and impact, technical depth, reliability and evaluation, product and experience, demo and communication.
- Submission deadline: **6 December 2026, 11:59 pm IST**.

## 15. Open decisions before coding

- Category scope is confirmed: internships, jobs, research conferences, learning, scholarships, hackathons, fellowships, grants and competitions. The first milestone supplies 24 synthetic examples.
- Gemini is selected for the current extraction and reviewed-import milestone; the provider remains behind an adapter.
- Select the first replaceable live-search provider. Prefer Olostep if a small access/quality spike succeeds; retain fixture fallback and a replayable verified discovery run.
- Decide whether to expose an API boundary; recommendation: no unless Keploy becomes a prize objective.
- Choose an open-source license before the repository becomes public.
- Confirm whether the demo is local-only or deployed; local-only is acceptable for the event.

## 16. Implementation strategy: Vertical slices

Prefer vertical slice development over horizontal, layer-by-layer implementation.

Break features into small, independently verifiable units of user value. Each slice should implement the minimum necessary functionality across the relevant layers of the application, such as the frontend, backend, database and tests.

For each slice:

1. Define one clear user-visible outcome.
2. Identify the minimum code changes required to achieve it.
3. Implement the feature end-to-end.
4. Integrate it with the existing application.
5. Verify it through relevant tests or direct functional checks.
6. Stop when the acceptance criteria are satisfied.

Do not implement entire technical layers in advance unless there is a specific architectural reason.

Avoid:

- Implementing multiple unrelated features in one task.
- Creating abstractions for hypothetical future requirements.
- Expanding scope into unrelated refactoring or cleanup.
- Leaving features partially implemented across multiple layers.
- Generating large amounts of code before verifying the first working path.

Preserve the existing architecture and conventions unless a change is necessary for the feature.

After completing a slice, report what changed, what was verified and any remaining limitations. Wait for approval before proceeding to the next substantial slice.

## 17. Planned post-MVP feature: automated email candidates

Opportunity newsletters may be collected through a narrow, read-only n8n Gmail
workflow, but their content remains untrusted. A labelled message may create an
Email Candidate; it may never create or update a trusted Discover record without
local review, official-source verification and explicit import confirmation.

The planned journey is: labelled email -> n8n candidate buffer -> explicit local
sync -> deterministic relevance preview -> quote-backed review -> official-page
comparison -> confirmed import -> existing save/application journey. Matching,
eligibility, application workspaces and reminders reuse the current services.

Product requirements:

- read only a user-created Gmail label and bounded recent/sender filters;
- ignore attachments and never mutate Gmail in the first version;
- retain exact supporting quotes and immutable message provenance;
- separate Email Candidates from trusted Discover listings;
- show email-versus-official-source conflicts and block silent import;
- keep n8n optional, with local paste/`.eml` import still available;
- use a separate signed retrieval secret and workflow from reminder delivery;
- test only synthetic messages and a demo Gmail account until privacy/OAuth work
  is complete.

The detailed product, n8n and security plan is in
`docs/email-candidate-collector.md`.

## 18. Account isolation and explicit AI sharing

Personal OIDC sign-in and per-account storage are now in scope. Authenticate
before opening a database; derive identity from verified issuer/subject claims.
Each account starts with an empty profile and cannot access another account's
profile, imports, email text, preferences, queue, saved records, drafts or reminders.
Anonymous synthetic demo sessions must also be isolated. Never assign legacy
shared data to a newly signed-in user automatically.

Document text processing defaults to local. Private Gemini requests require a
preview, editable redaction, explicit account/payload/provider/model/purpose-bound
consent, and a metadata-only receipt. Changed requests require fresh approval.
Local reminder approval and calendar downloads remain available; the fixed-recipient
demo n8n workflow must not send account data.

Acceptance: two account sessions cannot read or modify each other's data;
unapproved private model requests fail before a provider client is created.

## 19. Reminder timing and observability

Reminder scheduling compares actual UTC instants at due and expiry boundaries.
Lead-time days mean 24 elapsed hours across DST. Legacy approved payloads must
remain valid through additive migrations. Concurrent workers and manual delivery
share an atomic claim. Recheck expiry and real time immediately before dispatch.

Live accounts use real-time matching; only synthetic demos expose a scenario date.
The user can choose a persistent IANA display timezone without rescheduling.
Worker heartbeats expose scheduled-check freshness and dispatch delay separately
from webhook acceptance and unconfirmed downstream delivery. Simulated CLI time
is allowed only in a no-send dry run. Verification must use isolated databases
and fake senders unless a real delivery is separately authorized.
