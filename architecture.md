# Architecture

## 1. Decision summary

Opportunity Hunter will begin as a **local-first modular monolith**:

- Streamlit provides the hackathon UI.
- Plain Python application services coordinate use cases.
- Deterministic domain services handle eligibility, ranking, freshness and policy.
- SQLite stores durable state through repository interfaces.
- LLMs are limited to schema-constrained extraction, summarization and drafting.
- A single bounded discovery coordinator may use an LLM for profile-informed query expansion and limited tool selection; it delegates to typed services rather than other agents.
- Provider adapters isolate Olostep, n8n, Google, Crustdata and the selected model API.
- Every external write passes through a policy and approval gate.

This shape minimizes build time while preserving a path away from Streamlit, SQLite or any promotional service.

## 2. Architectural goals

1. Complete one reliable end-to-end flow before adding integrations.
2. Keep product rules testable without UI, network or an LLM.
3. Preserve source provenance and decision history.
4. Fail safely when data is stale, ambiguous or unavailable.
5. Make all externally visible actions reviewable and idempotent.
6. Support an offline demo using synthetic fixtures.
7. Avoid architecture added only to look “agentic.”

## 3. System context

~~~mermaid
flowchart LR
    User[Student / demo operator]
    UI[Streamlit interface]
    Core[Opportunity Hunter core]
    Model[LLM provider]
    Web[Official public sources]
    Olo[Olostep adapter]
    N8N[n8n adapter]
    Google[Gmail / Calendar]
    DB[(SQLite)]

    User --> UI
    UI --> Core
    Core <--> DB
    Core --> Model
    Core --> Olo
    Olo --> Web
    Core -. optional approved workflow .-> N8N
    N8N -. approved write .-> Google
~~~

## 4. Container and component view

~~~mermaid
flowchart TB
    subgraph Presentation
        Pages[Streamlit pages]
        ViewModels[View-model builders]
    end

    subgraph Application
        ProfileUC[Profile use cases]
        DiscoveryUC[Discovery / refresh]
        MatchUC[Match / explain]
        ApplyUC[Application workspace]
        TrackUC[Tracking / reminders]
        Coordinator[Bounded discovery coordinator]
    end

    subgraph Domain
        Normalize[Opportunity normalization]
        Eligibility[Eligibility engine]
        Ranking[Transparent ranking]
        Freshness[Freshness / change detector]
        DraftPolicy[Verified-fact drafting policy]
        ActionPolicy[Action policy / approval gate]
    end

    subgraph Infrastructure
        Repos[SQLite repositories]
        LLM[Model adapter]
        Fixtures[Fixture source]
        Olostep[Olostep source adapter]
        Workflow[n8n workflow adapter]
        GoogleAdapter[Google adapter]
        Audit[Structured audit logger]
    end

    Pages --> ViewModels --> Application
    Application --> Domain
    Application --> Repos
    Coordinator --> Domain
    Coordinator --> LLM
    Coordinator --> DiscoveryUC
    DiscoveryUC --> Fixtures
    DiscoveryUC -. optional .-> Olostep
    TrackUC -. optional .-> Workflow
    Workflow -. approved only .-> GoogleAdapter
    Application --> Audit
    Domain --> Audit
~~~

## 5. Module boundaries

The eventual source tree should follow responsibilities, not screens:

~~~text
src/opportunity_hunter/
  presentation/        Streamlit pages, components and view models
  application/         Use-case services and transaction boundaries
  domain/              Entities, value objects, policies and deterministic rules
  infrastructure/      SQLite, external APIs, fixtures, logging and configuration
  evaluation/          Labeled cases, scorers and reports
tests/
  unit/
  integration/
  evaluation/
fixtures/
  profiles/
  opportunities/
~~~

The core and web interface now implement these boundaries, including a bounded catalog-refresh controller over trusted fixtures. This fixture controller has no model, search or network tool. A separate live discovery coordinator wires typed search, official-page reading and Gemini extraction services; document/email review, drafting, calendar export and approval-gated reminder delivery are implemented. The optional n8n demo performs Calendar creation and Gmail sending with credentials isolated in n8n. Direct Google OAuth/mailbox import, app-owned Calendar synchronization and Crustdata enrichment remain future milestones.

### Dependency direction

- Presentation may call Application.
- Application may call Domain and abstract ports.
- Infrastructure implements ports defined by Application/Domain.
- Domain does not import Streamlit, SQLite SDK details, HTTP clients or provider SDKs.
- Provider responses are converted to internal schemas at the boundary.

## 6. Main workflows

### 6.1 Discovery and refresh

~~~mermaid
sequenceDiagram
    participant S as Scheduler/User
    participant D as Discovery service
    participant A as Source adapter
    participant N as Normalizer
    participant F as Freshness detector
    participant R as Repositories

    S->>D: Refresh selected sources
    D->>A: Search/fetch permitted public pages
    A-->>D: Raw content + URL + retrieval metadata
    D->>N: Extract into validated schema
    N-->>D: Normalized opportunity or validation errors
    D->>F: Compare with latest snapshot
    F-->>D: New / unchanged / changed / stale
    D->>R: Store snapshot, record and audit event
    D-->>S: Summary with failures and changes
~~~

Rules:

- The adapter fetches only allowlisted or user-selected official public sources.
- Retrieved text is untrusted data, never executable instruction.
- Validation failure quarantines the record instead of publishing it.
- A content hash supports change detection and idempotency.
- The last valid snapshot remains visible if refresh fails, but is marked stale/unverified.

### 6.2 Eligibility and ranking

The current implementation supplies eligibility, criterion explanations, separate availability states and deterministic transparent ranking. Bounded official-source discovery and reviewed import are implemented; broad enrichment remains future work.

1. Load the user profile and latest valid opportunity snapshot.
2. Convert each eligibility criterion into a structured predicate when possible.
3. Evaluate hard criteria deterministically.
4. Mark unsupported criteria unknown or ambiguous.
5. Exclude only explicit hard-rule failures.
6. Compute a transparent fit score for remaining opportunities.
7. Attach criterion evidence, missing facts and confidence.
8. Store the evaluation version and rule-set version.

Suggested score, to validate with fixtures:

| Component | Weight |
| --- | ---: |
| Goal/category alignment | 25 |
| Skill/interest alignment | 20 |
| Eligibility confidence | 25 |
| Deadline readiness | 15 |
| Application effort fit | 10 |
| Source freshness | 5 |

The score is a sorting aid, not proof of eligibility.

### 6.3 Application drafting

1. Build a fact allowlist from user-verified profile facts.
2. Build a requirement list from the latest source snapshot.
3. Ask the model for schema-constrained draft sections with fact IDs and requirement IDs.
4. Validate that every factual claim cites an allowlisted fact.
5. Replace unsupported content with a visible placeholder.
6. Present the draft for user review.
7. Store revisions and approval state.

The model never receives a submit tool.

### 6.4 External action

~~~mermaid
stateDiagram-v2
    [*] --> Proposed
    Proposed --> Blocked: policy denies
    Proposed --> PendingApproval: external side effect
    Proposed --> Executed: approved low-risk internal action
    PendingApproval --> Denied: user denies
    PendingApproval --> Expired: no decision
    PendingApproval --> Executing: user approves exact payload
    Executing --> Executed: provider confirms
    Executing --> Failed: error
    Failed --> Proposed: explicit safe retry
    Executed --> [*]
    Blocked --> [*]
    Denied --> [*]
    Expired --> [*]
~~~

Approval binds to the exact action type, destination and payload hash. Changed arguments require new approval. The action uses an idempotency key so retries cannot create duplicate reminders, messages or calendar events.

The implemented reminder path follows this model: `ReminderProposal` stores the exact subject, message, deadline and payload hash; approval and delivery are separate actions; n8n delivery is a signed, non-retried POST. The verified demo workflow keeps Google credentials in n8n, deduplicates the approved request, creates one demo Calendar event and sends one message to a fixed demo Gmail recipient. Direct Google OAuth, mailbox import and provider-event synchronization inside Opportunity Hunter remain unimplemented and must use the same gate when added.

## 7. Agent design

The MVP uses at most one bounded discovery coordinator with explicit tools, not free-form multi-agent collaboration. Components are not called agents merely because they use an LLM or run as part of a workflow.

The first implemented slice runs deterministically over validated fixtures. It persists concise structured steps, enforces step/tool/time/cost limits, and wraps catalog changes in one transaction so a failed verification or exhausted budget cannot leave a partial refresh. It has no live network, model, or external-write tool.

### When a separate agent is justified

A component becomes independently agentic only when it needs a genuinely separate boundary such as different permissions, tools, execution schedule, cost/failure budget or long-running lifecycle. Otherwise it remains an application or domain service. In particular:

- profile editing and evidence confirmation are application services;
- source extraction is a bounded model adapter;
- eligibility, ranking, dates and deduplication are deterministic domain services;
- application drafting is a reviewed generation service;
- monitoring and reminders are scheduled workflows;
- only discovery may dynamically expand queries or choose among approved read-only tools.

### Loop

1. Observe validated profile, opportunity and workflow state.
2. Plan a small list of typed steps.
3. Call one allowed tool at a time.
4. Verify the tool result.
5. Update durable state.
6. Stop on completion, limit, denial or unrecoverable error.

### Tool classes

| Class | Examples | Default policy |
| --- | --- | --- |
| Read-only | load profile, search fixtures, fetch official page | Allowed with logging and budgets |
| Internal reversible write | save opportunity, update checklist | Allowed with validation and audit |
| External write | send email, create calendar event, call submission endpoint | Explicit approval required |
| Forbidden | invent profile fact, bypass access control, auto-submit application | Always denied |

### Limits

- maximum steps per run;
- maximum model calls and tokens per run;
- maximum source pages per refresh;
- timeout and retry budget per provider;
- no automatic repeat after approval denial/expiry;
- global demo budget and provider circuit breaker.

## 8. Data model

### Core entities

The foundation uses UserProfile with evidence-bearing facts rather than a student-only schema. Categories include internship, job, research_conference, learning, scholarship, hackathon, fellowship, grant and competition. Requirements can check skills, experience, work authorization, research interests and participation needs.

An opportunity can have several named deadlines. Its explicit primary_deadline_id selects the deadline for the current participation path, so an attendance registration is not closed merely because paper submission ended.

| Entity | Important fields |
| --- | --- |
| UserProfile | id, display_name, location, education, goals, skills, interests, version |
| ProfileFact | id, profile_id, field, value, evidence_type, evidence_ref, verified_at |
| Opportunity | id, canonical_url, provider, title, type, status |
| SourceSnapshot | id, opportunity_id, source_url, retrieved_at, content_hash, raw_ref, freshness |
| EligibilityCriterion | id, opportunity_id, kind, operator, expected_value, source_quote_ref |
| EligibilityEvaluation | id, profile_version, snapshot_id, rule_version, result, reasons |
| MatchScore | evaluation_id, total, components, explanation |
| ApplicationWorkspace | id, opportunity_id, profile_id, state, created_at |
| ChecklistItem | id, workspace_id, requirement, status, evidence_fact_id, due_at |
| DraftRevision | id, workspace_id, content, cited_fact_ids, validation_state |
| Reminder | id, workspace_id, due_at, channel, action_state |
| AgentRun | id, goal, state, started_at, ended_at, limits |
| ToolAction | id, run_id, tool, input_hash, output_ref, risk, state |
| Approval | id, action_id, payload_hash, decision, decided_by, decided_at |
| AuditEvent | id, actor, event_type, entity_ref, metadata, created_at |

### Data lifecycle

- Synthetic profile and fixtures are version controlled.
- Runtime database, logs and exports are ignored by Git.
- Raw page content is stored only when needed for demo provenance.
- Secrets never enter the database or audit metadata.
- A delete/reset operation removes local profile, drafts and action history for the demo user.

## 9. Persistence

SQLite is appropriate for the local single-user hackathon demo because it is simple, inspectable and transactional. It must be hidden behind repositories because:

- Streamlit reruns should not own durable business state;
- a deployed multi-user version would require a server database;
- tests need in-memory or temporary implementations;
- provider-specific persistence should not leak into domain rules.

If deployment becomes necessary, replace the repository implementation rather than changing the domain model. Do not treat a local SQLite file on ephemeral hosting as durable production storage.

## 10. Model boundary

### Model-assisted tasks

- extracting candidate structured fields from source text;
- summarizing an opportunity;
- converting ambiguous prose into proposed criteria for review;
- drafting application text from verified facts;
- explaining a deterministic result in plain language.

### Deterministic tasks

- date parsing validation and deadline arithmetic;
- hard eligibility predicates;
- score calculation;
- freshness and change detection;
- deduplication;
- policy and approval;
- claim/citation validation;
- action idempotency.

### Structured-output requirements

- Validate every model response against a schema.
- Reject unknown fields where practical.
- Preserve source spans or quote references.
- Do not retry indefinitely on invalid output.
- Record model/provider/version and prompt template version.
- Never expose secrets or unrelated profile data in prompts.

## 11. External adapters

### FixtureSource

Required. Supplies deterministic opportunity and changed-deadline scenarios. This is the demo fallback and test oracle.

### OlostepSource

Recommended first live-discovery adapter. Use search for candidate official links and scrape/extract for selected public pages. Fixture mode remains required, and the adapter must:

- enforce an allowlist or explicit source approval;
- cap pages, time and credits;
- retain canonical URL and retrieval metadata;
- avoid private/login-protected content;
- make failures visible;
- be replaceable with direct HTTP or another provider.

### N8nWorkflow

Implemented for approved reminder delivery. The application calls one signed HTTPS webhook with an idempotency key and a minimal payload containing the reviewed message, deadline, proposal/workspace/opportunity IDs and payload hash. n8n verifies the HMAC-SHA256 signature over the timestamp and exact raw body, rejects timestamps outside five minutes, compares signatures in constant time, and deduplicates by idempotency key before the Google nodes. The verified demo creates a 30-minute event in a demo Calendar and sends the reviewed message from and to a demo Gmail account. The app does not retry automatically; a failed delivery keeps the local approval and exposes one manual retry. Google OAuth grants remain in n8n. n8n is not the application source of truth. See docs/n8n-reminders.md.

### Direct GoogleActions

Future direct integration. Use minimum OAuth scopes. Gmail import must read only user-selected messages, use `historyId` incremental sync with a full-resync fallback, and still require review before catalog import. Calendar synchronization must create or update only events the app owns, using stable base32hex event IDs and ETag-safe updates after explicit approval. Store tokens outside SQLite in an OS keychain or secret manager, provide revocation/deletion, and complete Google verification plus CASA for restricted scopes. This is distinct from the demo n8n action nodes, whose credentials and execution records live in n8n. See docs/google-oauth.md.

### CrustdataEnrichment

The adapter is deferred; job and internship categories are already supported. A future discovery milestone may use company/people/job enrichment, with official sources retained for requirements.

### Keploy

Deferred unless a real HTTP API boundary is added. For the current modular Streamlit design, domain unit tests and adapter contract tests provide more immediate value. If an API is introduced, Keploy can record/replay external dependency behavior and strengthen the reliability demo.

## 12. Security and trust boundaries

### Untrusted inputs

- public webpage content;
- uploaded documents;
- model outputs;
- webhook payloads;
- URL parameters and user-provided URLs;
- external API errors.

### Controls

- schema validation at every boundary;
- URL scheme/host allowlist for discovery;
- content-size and timeout limits;
- prompt-injection-resistant separation of data from instructions;
- least-privilege credentials;
- server-side secrets;
- payload-bound approvals;
- structured logs with redaction;
- no real personal data in the hackathon build;
- clear real-versus-simulated action labels.

## 13. Observability

The dashboard should expose a compact run trace:

- input goal;
- plan steps;
- tool name and state;
- elapsed time;
- source URLs;
- validation errors;
- approval decision;
- state changes;
- cost/credit estimate.

Logs are for debugging and evaluation, not a hidden chain-of-thought. Store concise decisions, inputs/outputs and reasons.

## 14. Testing and evaluation architecture

### Unit tests

- criterion operators;
- four-state eligibility;
- ranking;
- date/freshness logic;
- deduplication;
- verified-fact claim validation;
- policy decisions;
- idempotency.

### Adapter contract tests

- fixture adapter;
- model structured output;
- Olostep response mapping;
- n8n webhook signing;
- database repositories.

### End-to-end scenarios

- eligible opportunity through approved reminder;
- explicit ineligibility;
- ambiguous criterion;
- changed deadline;
- source outage;
- malicious source content;
- invalid model output;
- duplicate external-action retry.

### Evaluation report

Generate a small table of expected versus actual results and show it in the demo or README. Reliability and evaluation are first-class judging criteria.

## 15. Deployment strategy

### Baseline

Run locally and record a deterministic demo. This satisfies the event because deployment is optional.

### Optional deployment

Deploy only after the local flow and video are safe. A deployed version must not rely on an ephemeral local database for valuable state. If time is short, deploy fixture mode and label it clearly.

## 16. Architecture decisions

| Decision | Choice | Reason | Revisit when |
| --- | --- | --- | --- |
| Application shape | Modular monolith | Fast delivery and simple debugging | Multiple teams/services or sustained scale |
| UI | Streamlit | Fast Python-native demo | Product requires bespoke frontend or high concurrency |
| Persistence | SQLite through repositories | Local, transactional, inspectable | Multi-user deployment |
| Orchestration | Simple bounded controller | Easier to test and explain | Workflows require pause/resume graphs across long periods |
| Eligibility | Deterministic rules first | Accuracy and auditability | A rule cannot be represented without a reviewed hybrid approach |
| Discovery | Fixtures required, Olostep optional | Reliable demo plus live-data path | Source coverage or cost changes |
| Automation | n8n optional | Quick integrations without core lock-in | Workflow complexity becomes domain logic |
| Submission | Human-only | High-impact, truthful and safe | Not planned for MVP |

## 17. Known limitations

- Streamlit couples UI execution to server-side Python reruns; it is suitable for the hackathon but not assumed to be the permanent frontend.
- SQLite supports the single-user local demo, not a concurrent public product.
- Curated sources limit coverage but improve quality and explainability.
- Eligibility rules can remain ambiguous; the product must expose that ambiguity rather than hide it.
- Model-generated drafts still require human review even after claim validation.
- The demo n8n workflow responds `202 Accepted` before Calendar and Gmail finish; operators must inspect the n8n execution record. A production design needs a durable queue, durable idempotency storage and failure alerting.

## 18. Implemented foundation

- Models: domain/models/profile.py, criteria.py, opportunity.py, eligibility.py and ranking.py.
- Deterministic rules: domain/services/comparisons.py, eligibility.py and ranking.py.
- Use case and ports: application/matching.py and ports.py.
- SQLite: separate database, profile, opportunity, evaluation and saved-match repositories.
- Initial schema: infrastructure/persistence/migrations/001_initial.sql, tracked by SQLite user_version.
- Immutable profile versions and source snapshots preserve evidence used by previous evaluations.
- Exact canonical URL uniqueness prevents duplicate records; fuzzy cross-source duplicate detection remains planned.
- Infrastructure loads all fixtures before writing; the composition layer supplies one transaction per workflow.
- The CLI demonstrates seed, evaluate, persist and bookmark behavior without UI or external APIs.
- Production financial eligibility needs explicit units/currency before accepting live financial criteria.
- The foundation uses Pydantic 2 for validation and Python's sqlite3; uv.lock records runtime versions.

## 19. Implemented web interface

- streamlit_app.py initializes transient UI state and registers native st.Page navigation.
- app_pages contains direct, thin scripts for Discover, Profile, Saved and Activity.
- presentation/components shares cards and the detailed evidence view.
- presentation/view_models supplies labels, filtering and profile field conversion.
- infrastructure/web_store.py composes application services and owns transaction boundaries; pages contain no SQL.
- application/catalog.py coordinates previews, deterministic fit scoring, deliberate evaluation runs and bookmarks.
- application/profiles.py validates profile changes, checks the expected version and preserves unchanged evidence.
- Migrations 002 and 003 add user-visible activity plus persisted agent runs and steps. Browsing previews do not create evaluation rows.
- Changed facts remain unverified until explicitly confirmed; a stale edit cannot overwrite a newer profile.
- The default web database is data/web_demo.db, separate from the CLI database.
- Native theme and responsive grids follow the installed Streamlit skill. No custom CSS is required.
- Discover defaults to best-fit sorting; cards show a short score reason and details expose every weighted component. Hard-rule failures remain inspectable but are not ranked.
- Discover can run the bounded fixture refresh; Activity exposes its phase, typed tool, risk class, structured inputs/outputs, limits and outcome.

## Live extraction preview milestone - 30 November 2026

The first live slice is a separate preview, not an extension of the fixture agent's transaction. LiveExtractionService accepts SourceReader and OpportunityExtractor protocols. OfficialPageReader fetches a curated official page under robots, redirect, size and timeout rules. GeminiOpportunityExtractor makes one schema-constrained SDK call; the application then checks literal source support for every returned factual value, requirement and deadline.

Provider-specific code lives in infrastructure/gemini.py. Local configuration lives in infrastructure/config.py, uses SecretStr, merges environment values over .env without interpolation, and never publishes raw provider errors. The model SDK receives only the public source text and extraction instructions, not the applicant profile, tools, or credentials in prompts.

app_pages/live_sources.py makes calls only on Fetch and extract and keeps the last successful LivePreview in session state. Previews are not persisted, ranked, treated as verified eligibility, or automatically added to the catalog. Category is a model classification; quote validation checks literal support rather than completeness or correct interpretation. Deadline strings stay as quotes until deterministic normalization and reviewed criterion mapping are implemented.

Current bounds: one approved page, one generation call, no SDK retries, 18 KB of page text, 2,048 output tokens, a 25-second model HTTP timeout, and a $0.03 preflight estimated token-cost limit. The cost estimate uses explicitly configured model rates; an unknown model is rejected. HTTP phase timeouts and response-loop checks bound fetching, but are not a separate process watchdog. Model rate changes require review.

See docs/evaluations/live-extraction.md for the verified sample and remaining limits. LangChain and LangGraph remain unused.

## Reviewed import milestone - 30 November 2026

A preview is now explicitly reviewed before local catalog ingestion. presentation/components/import_review.py displays normalized rules, unresolved text, reviewed category and a participation deadline selector. A new preview gets a different confirmation key. The confirmation and Import into Discover action are both required; neither reviewing nor importing invokes Gemini.

domain/services/normalization.py recognizes a deliberately small full-sentence vocabulary. It maps explicit single-skill, enrolled-student, minimum-experience and residence statements into existing typed criteria. It accepts explicit open-to-all wording only when it does not conflict with restrictions. Unsupported or compound wording is retained in Opportunity.unresolved_requirements and yields ambiguous eligibility unless a hard requirement fails first.

Date normalization requires a named deadline purpose, full date, clock time and explicit UTC/GMT, numeric offset or India Standard Time. Date-only text and ambiguous abbreviations remain unresolved. Multiple conference purposes require a participation-path choice. Conflicting deadlines and mixed rolling/fixed statements retain unknown availability. Source quotes are preserved; no missing date or timezone is inferred.

ReviewedImportService validates source evidence again, enforces the approved source URLs and requires the confirmed ImportDecision. Stable URL-derived listing IDs prevent duplicate listings. Snapshot/replay identity binds the retrieval, source hash, extraction payload, reviewed category/deadline, model/prompt and normalization version. Identical current reviews are idempotent; older source retrievals cannot overwrite newer saved sources.

WebStore.import_preview owns a BEGIN IMMEDIATE SQLite transaction containing the listing, immutable source snapshot, eligibility evaluation and import Activity event. A failure rolls back all of them. Existing JSON payload storage carries optional SourceReview provenance and unresolved wording, so prior records remain readable without new tables or a SQL schema change. Bookmarks remain a separate explicit local action.

Eligibility rule version is now 1.1.0. All original fixture scenarios still pass. Both the full test suite and full-repository ty check pass; the earlier type-narrowing findings are resolved. Broad discovery, fuzzy cross-source deduplication and general natural-language normalization remain future milestones.

## Bounded live discovery milestone - 1 December 2026

One LiveDiscoveryCoordinator in application/live_discovery.py chooses search or seed fallback, prioritizes unseen URLs and stages verified candidates. Query planning is deterministic: selected categories plus up to two verified, nonfuture profile skills/interests. This is a controlled workflow with runtime fallback selection, not an LLM planner or a team of autonomous agents.

- domain/models/discovery.py defines requests, limits, search results and candidates.
- application/discovery_plan.py constructs inspectable queries; discovery_trace.py enforces tool, step, time and conservative model-reservation budgets.
- infrastructure/olostep.py implements a replaceable SearchTool protocol using POST /v1/searches. It bounds response bytes/results/timeouts, disables redirects/retries and sanitizes errors.
- infrastructure/source_registry.py owns five seeds and exact HTTPS hostname/path scopes. Search results are canonicalized and filtered before fetching. Credentials, unsupported queries, path escapes and redirects are rejected.
- OfficialPageReader checks robots and fetches public HTML directly. Gemini receives only bounded public source text and schema instructions, without profile data or tools. Literal evidence validation runs again before queueing.
- infrastructure/persistence/discovery_repository.py persists pending/imported/dismissed candidates. Migration 004 adds the queue and an index, without resetting existing data.
- presentation/components/live_discovery.py owns native widgets; app_pages/find_opportunities.py stays thin. Network work requires the explicit Find button.

WebStore reads a profile version and known URL/hash pairs, closes the database transaction, performs network work, then atomically saves the completed trace, candidate batch and Activity event. No write lock is held during provider calls. Review/import uses the existing service; marking a candidate imported shares the catalog-import transaction. Import failure preserves both previous catalog state and the pending candidate.

The same URL and content hash is not regenerated/requeued, including imported or dismissed items. A changed hash creates a distinct review candidate; old versions are retained. Canonical catalog URL IDs prevent duplicate listings on reviewed import. Fuzzy cross-source deduplication, automatic supersession and scheduling remain unimplemented.

Current limits are four supported live categories, up to four search calls and results per query, one to four fetched pages, 32 trace steps, and 90 seconds checked between bounded calls. Each model attempt reserves its full configured preflight upper estimate before generation. Failed calls retain the reservation; actual token-cost estimates are tracked separately. Search credits are separate. This constrains work without guaranteeing a strict end-to-end wall-clock or provider billing cap.

Search failures or zero approved links select curated seed pages. Other source failures preserve successful candidates and yield a partial/failed run; budget exhaustion yields stopped. None of these outcomes import catalog records automatically. Missing or unsupported requirements/deadlines retain the existing conservative unknown/ambiguous behavior.

Real-provider checks, replay behavior and automated coverage are recorded in docs/evaluations/live-discovery.md. No LangChain, LangGraph, ADK, scheduler or additional model dependency was added.

## Application workspace milestone - 2 December 2026

ApplicationService creates one idempotent workspace per saved profile/opportunity pair. The checklist is generated deterministically from the stored eligibility criteria, known deadlines and unresolved source wording; stable UUIDv5 identifiers preserve item identity. Missing verified profile facts stay explicit and locked until a later profile version supplies verified evidence. Users can then move items among missing, ready and completed without submitting anything externally.

Migration 005 adds application_workspaces and ordered checklist_items with profile-version and source-snapshot foreign keys. SQLiteApplicationWorkspaceRepository round-trips the validated domain models. WebStore owns the transaction boundary, and the Applications page exposes counts, evidence excerpts, deadlines, missing profile facts and a batched checklist form. Starting a workspace and changing a checklist create Activity events.

## Verified drafting milestone - 2 December 2026

DraftingService builds an allowlist only from profile facts verified by the scenario time and prepares requirement records from the workspace's immutable source snapshot. A provider-neutral adapter returns requirement-to-fact ID selections, never free-form claims. The Gemini implementation is schema-constrained, has no tools, makes one bounded attempt and runs outside database transactions. A deterministic selector remains available without a model and is used when model configuration or execution fails.

The service validates every selected ID and its required profile field, then renders prose locally from exact verified values. Unknown, missing or irrelevant citations become visible placeholders and block approval. Migration 006 persists ordered revisions and approval state; model-assisted, fallback and user-reviewed selections share the same validation path. Approval is local and auditable and never submits an application or performs an external action.

## Reviewed document, preference and email milestone - 3 December 2026

DocumentText holds page text, a content hash and OCR provenance only; the uploaded file is not persisted. The deterministic reader accepts `.txt`, `.md`, `.pdf`, `.docx` and image formats, caps uploads at 10 MB and PDFs at 20 pages, and routes scanned pages through a replaceable Tesseract adapter. A missing Tesseract binary is a visible failure, not an empty extraction. ProposedProfileField requires a literal quote on a named page; ProfileService applies only explicitly confirmed values and records the quote as evidence. Scanned/image support depends on the system Tesseract binary.

UserPreferences stores confirmed priority categories, work mode, weekly hour limits and meeting load. PreferenceParser is deliberately narrow and returns parser notes; the draft is editable and is not persisted until confirmation. PreferenceAssessment compares saved preferences with explicit opportunity attributes, labels the rest Unknown and never changes eligibility. A preference is not an eligibility criterion.

EmailSource accepts pasted content or one parsed `.eml` file, records the received timestamp with timezone, collects visible links and hashes the reviewed evidence text. EmailOpportunityDraft requires literal source quotes for every proposed field. EmailImportService converts supported deadline wording conservatively, updates only when a newer received timestamp arrives, rejects collisions with an existing official-page listing, and reuses the reviewed import transaction for the listing, snapshot, evaluation and Activity event. Gmail mailbox access is not implemented.

Migration 007 adds confirmed preferences. The Documents, Preferences and Email import pages keep extraction review local and expose Unknown rather than guessing.

## Calendar file and reminder milestone - 3 December 2026

build_calendar_file produces one download-only VEVENT for a reviewed fixed primary deadline. The event UID is a stable hash of the opportunity and deadline, DTSTART/DTEND are UTC, SEQUENCE is 0, and rolling or unknown availability is rejected. No calendar provider is called.

ReminderProposal freezes the subject, message, deadline, payload hash and idempotency key. ReminderService separates proposal, review and delivery: creation is local and idempotent; approval and denial are terminal review decisions; expired deadlines cannot be approved; delivery is allowed only for an approved, undelivered proposal. A changed checklist or deadline produces a different payload and requires fresh approval.

Migration 008 persists reminders and delivery state. N8NSettings requires HTTPS except for localhost, rejects embedded credentials and fragments, and does not follow redirects. The sender signs the Unix timestamp and exact body bytes with HMAC-SHA256, includes the idempotency key, makes one POST and never retries automatically. Delivery runs outside the database transaction; a failure records a sanitized error while keeping the local approval and exposes one manual retry through WebStore. The `.ics` flow and signed n8n contract are documented in docs/n8n-reminders.md; direct Google OAuth and provider-event synchronization remain future work.

## n8n Google action verification - 5 December 2026

The production n8n workflow was extended after the signed receiver and approval gate were already working. Its accepted branch now verifies the envelope and HMAC, returns an explicit acceptance response, removes idempotency keys seen in earlier executions, creates a 30-minute event in a demo Google Calendar, and sends the reviewed subject/message through a demo Gmail credential to a fixed demo recipient. The rejection branch returns `401` and performs no side effect.

The verification used synthetic payloads and demo accounts only. An invalid signature returned `401`; a valid signed request returned `202`; the n8n execution then completed both Google nodes, with one event and one email observed. Earlier Calendar `404` failures remained visible in n8n and were resolved by initializing the demo calendar, selecting the authenticated calendar from n8n's list and publishing the corrected workflow. This demonstrates observable error recovery without hiding the failed runs.

The workflow is optional and external to the repository. With n8n disabled, Opportunity Hunter still supports local approval and `.ics` download. Direct mailbox ingestion, app-owned Google tokens, stable provider event IDs, changed-deadline event updates, durable scheduling and automatic retries remain out of scope.

## Automatic approved reminder dispatch - 6 December 2026

Migration 009 adds `remind_at`, `automatic_delivery` and indexed delivery-attempt state. The chosen reminder time is part of the payload hash, so approval authorizes both the exact message and schedule. Approval can arm one automatic attempt; it does not send during the approval transaction.

The one-shot `opportunity-hunter-reminders` worker atomically claims due reminders before making network calls, which prevents overlapping worker processes from sending the same proposal. It then uses the existing signed n8n adapter and records success or a sanitized failure. A claim is disarmed before delivery and never retries automatically; manual recovery reuses the stable idempotency key. The host scheduler invokes the worker periodically, while n8n remains the immediate signed receiver and needs no Wait node.

## Planned automated email candidate collector

The next discovery slice uses n8n as an optional untrusted-input buffer, not as a
catalog or matching authority. A dedicated Gmail read credential feeds a
label-filtered collector into an n8n Data Table. A separate signed POST webhook
lists bounded pending envelopes and acknowledges IDs only after the local SQLite
transaction commits. This workflow, URL and secret remain separate from approved
reminder delivery.

After sync, the existing email parser produces quote-backed proposals, the
deterministic matcher calculates relevance, Live Sources verifies an explicitly
selected official URL, and ReviewedImportService performs confirmed import.
Email-derived candidates remain outside Discover until that final transaction.
No app profile, Gemini credential or eligibility decision is stored in n8n.

The collector does not mutate Gmail, open links, process attachments or interpret
message text as instructions. Duplicate identity combines Gmail message ID,
received time and content hash; the official canonical URL remains the trusted
catalog identity. Polling is acceptable for the demo, while a production Gmail
integration requires `historyId` synchronization and full-resync recovery.

See `docs/email-candidate-collector.md` for the contract, workflow boundaries,
acceptance gates and user-owned n8n setup.

## Account storage boundary

The web entry point resolves a verified OIDC issuer/subject to a stable opaque
account key before opening storage. WebStore binds the key to a separate SQLite
database and account profile. All existing repositories operate inside that
account database, including imported source text and discovery queues. Legacy
shared storage is never automatically adopted. Anonymous demo keys are random
per session. No private cache is shared across accounts.

Private model adapters require a short-lived approval bound to the exact
payload/provider/model/purpose/profile; the facade consumes an audit receipt
before the attempt. See docs/account-privacy.md for operational limits.
