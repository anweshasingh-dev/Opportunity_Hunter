# Opportunity Hunter

> Account privacy update: the web app defaults to OIDC sign-in. Configure .streamlit/secrets.toml using [the example](.streamlit/secrets.example.toml). Each signed-in account has its own database and an empty initial profile; the old shared web_demo.db is never attached to a new account. For offline synthetic use, explicitly select demo mode as below. Document parsing is local by default; Gemini and AI drafting require preview and consent. See [account privacy and storage](docs/account-privacy.md) for storage paths, legacy data, consent, demo-session persistence and reminder delivery limits.

Opportunity Hunter is an evidence-backed opportunity discovery and application-planning tool for students, researchers and professionals. It supports internships, jobs, research conferences, learning opportunities, scholarships, hackathons, fellowships, grants and competitions.

> Status: the offline catalog, deterministic eligibility, relevance ranking, four recommendation lanes, bounded live discovery, reviewed import, application checklists, verified-fact drafting, quote-backed document extraction, confirmed preferences, reviewed email import, downloadable calendar files and approval-gated reminders are implemented. An approved reminder can be armed for a chosen lead time; a one-shot worker atomically claims due reminders and delivers each exact payload once to a signed n8n webhook. The verified demo workflow deduplicates the request, creates an event in a demo Google Calendar and sends the reviewed message to a fixed demo Gmail recipient. Direct Google OAuth or mailbox access inside the app and Crustdata enrichment are not implemented; the host must schedule the worker.

Current review and delivery safeguards, compatibility behavior and remaining external limits are documented in [docs/review-guards.md](docs/review-guards.md).

## App screenshots

| Discover opportunities | Review and edit your profile |
| --- | --- |
| ![Opportunity Hunter Discover page with eligibility filters and opportunity cards](docs/screenshots/discover-desktop.png) | ![Opportunity Hunter Profile page with editable education, experience and skills](docs/screenshots/profile-desktop.png) |

## Architecture at a glance

~~~mermaid
flowchart LR
    User[Demo user] --> UI[Streamlit review UI]
    UI --> Core[Deterministic eligibility, ranking and checklists]
    Core <--> DB[(SQLite)]
    UI --> Agent[Bounded discovery coordinator]
    Agent --> Search[Approved-source search]
    Agent --> Extract[Evidence-checked extraction]
    UI --> Approval{Exact reminder approved?}
    Approval -- No --> Local[Keep action local]
    Approval -- Yes --> Signed[Signed HTTPS webhook]
    Signed --> Verify[n8n HMAC, timestamp and deduplication]
    Verify --> Calendar[Demo Google Calendar]
    Calendar --> Gmail[Demo Gmail delivery]
~~~

The discovery coordinator can select bounded read-only tools, while eligibility, ranking, persistence and external-action policy remain deterministic. Calendar and Gmail credentials stay in n8n and are not stored by the Streamlit application.

## Run the current milestone

Requires Python 3.12+ and uv. Run from the repository root:

~~~powershell
uv sync --locked
$env:OPPORTUNITY_HUNTER_AUTH_MODE = "demo" # Synthetic, isolated browser session
uv run streamlit run streamlit_app.py
~~~

Open the local URL printed by Streamlit, usually http://localhost:8501.

- Find opportunities: search approved official sources for internships, jobs, research conferences and learning opportunities, then review candidates before import.
- Discover: search/filter all nine catalog categories, inspect the relevance score and criterion evidence.
- Demo catalog refresh: reload and verify trusted fixtures through a bounded observe/plan/act/verify/update loop. This is not live web discovery.
- Profile: edit the synthetic applicant; Save creates a new profile version.
- Documents: upload a text file, PDF, DOCX or image and review quote-backed profile proposals. The original file is not stored.
- Preferences: turn special notes into an editable preference draft, then confirm it. Preferences are shown separately from eligibility and never disqualify an opportunity.
- Email import: paste an email or upload one `.eml`, review the exact quoted evidence and import only after confirmation. No mailbox is connected.
- Saved: add/remove bookmarks and revisit their current eligibility.
- Applications: start from a saved opportunity, review a deterministic evidence/deadline checklist and persist missing, ready or completed states. Download a reviewed `.ics` calendar file, prepare a reminder proposal for the reviewed primary deadline and optionally deliver the approved payload to the signed n8n workflow.
- Activity: view persisted profile, bookmark, evaluation, email import, calendar and reminder actions, including structured run steps.

The web app uses account-specific databases under data/web_demo_accounts; data/web_demo.db is legacy storage. Signed-in account data survives refreshes and restarts. Anonymous demo data belongs to one session and cannot be reopened from a fresh session. Browsing previews eligibility without adding history; Record eligibility checks stores a full run.

Unsaved profile drafts stay in the current browser session after field changes and page navigation. Save profile is the only action that persists them to SQLite. Demo matching uses the explicit scenario date; live accounts and reminder delivery use actual time. The saved sidebar display timezone changes presentation only.

## Find opportunities across approved sources

Keep your existing .env. Configure LLM_API_KEY for Gemini and OLOSTEP_API_KEY for Olostep; never paste keys into chat or commit them.

1. Restart Streamlit after backend updates, then open Find opportunities.
2. Choose internships, jobs, research conferences or learning opportunities. Inspect Queries and approved sources.
3. Choose Olostep web search, or Approved-source scan to check seed pages without a search key.
4. Click Find opportunities. Review the queued source text, category, requirements and deadlines.
5. In a synthetic demo, set its scenario date to today; live accounts use current time automatically. Confirm your review and click Import into Discover. Bookmark separately if useful.

The query planner uses selected categories and up to two verified skills/interests. Only these short query terms go to Olostep; Gemini receives public page text without the applicant profile. Search results cannot expand the approved HTTPS host/path policy. Nine seed pages currently cover Google and Microsoft learning, CERN internship/graduate/professional programmes and ICML 2027. Programme overviews are not proof of an active vacancy.

Runs allow at most four search requests, six results per query and the selected one to four pages. The default page limit is three. A 90-second between-call budget and per-request timeouts constrain the run; this is not a process watchdog. DISCOVERY_MAX_COST_USD defaults to $0.03 in conservative preflight model reservations, subject also to the per-call LLM limit. Search credits, taxes and provider billing adjustments are separate. There are no automatic retries or background searches.

In Discover, use the Imported opportunities or Saved opportunities catalog view to find these records without the demo listings. Changing views clears old search/category/status filters. Choose Show up to > All to see every match, including records beyond the first 24. After import, Open imported opportunity and View imported opportunities remain available for the current session, even when the pending queue is empty.

Pending candidates and concise run traces persist in SQLite. Normal discovery skips known canonical URLs before spending the fresh-page budget. An explicit refresh option revisits known pages; the same URL and text hash is not extracted or queued again, including after import or dismissal, while changed text may create another review candidate. Trailing-slash URL variants share one identity; fuzzy cross-source deduplication is not implemented. A search failure or no approved results uses curated seeds, visibly recorded in Activity. Valid partial results survive other source failures. Reviewing, importing, dismissing and navigation make no provider calls.

See [live-discovery verification](docs/evaluations/live-discovery.md) for the real-provider checks and limits.

## Extract, review and import a live source

The offline app still runs without keys. To test Gemini:

1. Keep your local `.env` in the project root, or create it if it does not exist. Git ignores this file; never commit it.
2. Set `LLM_API_KEY` locally; use `LLM_PROVIDER=gemini` and `LLM_MODEL=gemini-3.5-flash-lite`.
3. Start or refresh the app. Live accounts use current time; synthetic demos can set their scenario date to today.
4. Open Live sources and click Fetch and extract.
5. Inspect the source quotes and the Review and import section. Choose the reviewed category and, when supported, the relevant participation deadline.
6. Check the review confirmation and click Import into Discover, then Open Discover to inspect the listing.
7. Use Save opportunity to bookmark it. The listing, source evidence and bookmark survive app restarts; Activity records the import.

Only an explicit click makes a network/model call. The source selector includes the curated Google, Microsoft, CERN and ICML seed pages. No profile data is sent. The preview stays in the browser session until explicitly imported. Import saves the reviewed listing, source snapshot, model provenance and an eligibility evaluation to SQLite, then records an Activity event. Category starts as a model suggestion and is confirmed in review. Quotes are checked for literal support, which does not establish meaning or completeness. Requirements on linked pages are not fetched. Only narrowly supported requirement and date wording is normalized by Python; unmatched requirements remain ambiguous, and incomplete/conflicting deadlines keep availability unknown. Conference paper and registration dates remain separate, with an explicit participation-path choice when multiple deadlines are recognized.

Repeated import of the same reviewed preview creates no duplicate listing, snapshot, evaluation or Activity event. New source snapshots retain history, and an older preview cannot replace a newer saved source.

Each attempt uses at most one generation request, an 18,000-byte page-text limit, 2,048 output tokens, a 25-second model HTTP timeout, no SDK retries or model tools, and a preflight token-cost estimate capped at $0.03 by default. Set LLM_MAX_COST_PER_RUN to change that limit. This is an estimate based on configured rates, not a provider billing cap; search/tool fees and taxes are excluded. Unknown model pricing fails closed.

The reader permits only curated HTTPS source URLs, checks robots.txt, rejects redirects and unsupported content, and limits response size and fetch duration. API errors and invalid evidence produce safe messages; the offline catalog and previous successful preview stay available.

The extraction smoke test is recorded in [docs/evaluations/live-extraction.md](docs/evaluations/live-extraction.md); the completed import/restart verification and normalization limits are in [docs/evaluations/reviewed-import.md](docs/evaluations/reviewed-import.md).

## Documents, preferences and email import

Open Documents to upload one file up to 10 MB: `.txt`, `.md`, `.pdf`, `.docx`, `.png`, `.jpg`, `.jpeg`, `.tif` or `.tiff`. PDFs are limited to 20 pages and extracted text to 200,000 bytes. The app reads the file in memory, extracts text with a PDF text layer or `python-docx`, and uses Tesseract only for scanned pages or images. Tesseract is a system prerequisite, not a Python-only dependency; without it, OCR fails safely with a visible message instead of guessing. Original uploads are not persisted.

Every proposed profile field must quote literal text from a specific page. You can review, edit or omit each proposal; only confirmed fields create a new profile version, and the quote is retained as evidence. A document is not treated as a complete or verified profile.

Open Preferences to paste special notes such as "internships first", "remote only" or "at most 20 hours per week". The conservative parser produces an editable draft and records which phrases it understood. Confirm the draft to save it. Preference checks appear beside opportunities as aligned, not aligned or Unknown; they are never hard eligibility rules. If an opportunity does not state work mode, hours or meeting load, the comparison stays Unknown.

Open Email import to paste a message or upload one `.eml` file. The email subject, sender, received timestamp with timezone, body and links are treated as untrusted source text. The app proposes a title, provider, category, description, official link, deadline quote and requirement quotes, and every proposal is shown with its literal quote. You can correct the draft and must confirm the review before import. The linked official page is the duplicate-prevention identity; a content hash identifies the email snapshot. Re-importing the same review is idempotent, a newer received message can update the existing listing, and an older message cannot overwrite a newer one. The app never reads a mailbox or sends email.

Direct Gmail mailbox OAuth and direct Google Calendar ownership inside the app remain future integrations. Their minimum scopes, Google verification/CASA requirements, token handling, incremental sync and stable calendar IDs are documented in [docs/google-oauth.md](docs/google-oauth.md). The separate n8n demo workflow can send an already-reviewed reminder and create its calendar event, but it never imports mailbox content into Opportunity Hunter.

## Calendar files and approval-gated reminders

Account workspaces support local reminder approval and calendar downloads. The external-delivery details below describe only the legacy local demo workflow; account delivery is disabled while n8n uses a fixed demo destination.

For a saved application with a reviewed, fixed primary deadline, Applications offers **Download calendar file (.ics)**. The file contains one 30-minute UTC event, a stable UID derived from the opportunity and deadline, `SEQUENCE:0`, the source URL and a verify-at-the-source warning. It is a download only: the app does not create a calendar event. Rolling or unknown deadlines cannot produce a file.

**Prepare reminder proposal** builds a local message from the current checklist counts, remaining items, the deadline label and timestamp, source URL and chosen 1/3/7/14-day lead time. Nothing is sent when the proposal is created. The exact subject, body, reminder time, payload SHA-256 and idempotency key are shown for review. Approving can keep the reminder local or arm it for one automatic delivery attempt. Denying is final; a proposal whose deadline passes is expired. A changed checklist, deadline or reminder time creates a new payload and requires a new approval.

“Automatic” means delivery happens without another click when the approved reminder time arrives. One approval is still required to authorize the exact message and schedule before Gmail or Calendar can be touched. It is not a recurring approval: once armed, the worker handles that reminder. A materially changed checklist, deadline or reminder time creates a new action and therefore needs a fresh approval.

If `N8N_WEBHOOK_URL` and `N8N_WEBHOOK_SECRET` are configured, approval offers a separate opt-in checkbox to arm automatic delivery. Run `uv run opportunity-hunter-reminders --db data/web_demo.db` every five minutes with the host scheduler. The worker claims each due reminder atomically and makes one signed HTTPS POST with an idempotency key, no redirects and no automatic retries. A 2xx response means n8n accepted the payload, not that a person received an email. On failure the local approval is kept, a sanitized error is stored and one manual retry is available. The setup, contract and receiver verification example are in [docs/n8n-reminders.md](docs/n8n-reminders.md).

**Required for automatic email and calendar actions:** configure and enable a host scheduler for the reminder worker. Selecting automatic delivery or leaving Streamlit open does not start a background process. If the scheduled task is disabled, approved reminders stay stored and no automatic webhook request, email, calendar event or n8n execution occurs.

A successful worker run with `"claimed": 0`, `"delivered": 0` and `"failed": 0` is normal: it means no approved, armed reminder in that database was due yet. The worker and Streamlit must point to the same database path.

The verified hackathon workflow uses only demo Google accounts. It verifies the raw-body HMAC and five-minute timestamp window before side effects, compares signatures in constant time, rejects invalid requests, deduplicates the stable idempotency key across executions, creates a 30-minute event at `deadline_at`, and sends the reviewed subject/message to a fixed demo Gmail address. Google credentials and OAuth grants live only in n8n. The workflow returns `202 Accepted` before the Google nodes finish, so the n8n execution record is the downstream success/failure source. This is suitable for the observable demo; a production version would use a durable queue and alerting.

## Original CLI

The original CLI remains available:

~~~powershell
uv run opportunity-hunter
uv run opportunity-hunter --category internship
uv run opportunity-hunter --category job
uv run opportunity-hunter --category research_conference
uv run opportunity-hunter --category learning --json
uv run python -m unittest discover -s tests -v
~~~

The equivalent module entry point is uv run python -m opportunity_hunter.

The demo seeds data/opportunity_hunter.db, evaluates opportunities, and bookmarks eligible records with open or rolling applications. Running it again preserves bookmarks and newer records; each run adds evaluation history.

No API keys are needed. The demo clock defaults to 28 November 2026 at 15:00 UTC for reproducible results. Override it with --as-of "2026-12-16T12:00:00+05:30". Select a database with --db and another fixture directory with --fixtures.

All 24 fixture listings and the profile are **synthetic**. Their example.org URLs are placeholders, not verified real opportunities.

## Implemented modules

~~~text
src/opportunity_hunter/
  domain/models/                 Profiles, opportunities, evaluations, applications, documents, preferences, emails and reminders
  domain/services/               Deterministic comparison, eligibility, ranking and preference rules
  application/                   Repository ports, matching, import, calendar and reminder use cases
  presentation/components/       Shared opportunity cards, evidence view and import review
  presentation/view_models/      Readable labels, filters, document and profile conversions
  presentation/state.py          Transient session initialization
  infrastructure/                Fixture loader, document/email readers, n8n client and SQLite implementations
    web_store.py                 UI facade and transaction composition
    persistence/migrations/      Versioned SQL schema
  cli.py                         Local demonstration and dependency wiring
fixtures/                        Synthetic records and expected outcomes
tests/unit/                      Model validation, eligibility, ranking, documents, email and reminders
tests/integration/               Persistence, adapters and complete workflows
tests/ui/                        Page and widget workflows with AppTest
streamlit_app.py                 Web entry point and native navigation
app_pages/                       Thin Discover, Profile, Documents, Preferences, Email import, Saved, Applications and Activity scripts
~~~

Domain logic has no dependency on SQLite, Streamlit or external providers. The application layer uses repository interfaces. The CLI wires those interfaces to concrete storage implementations.

Run uv run ty check to type-check the full repository. The 273 tests cover application workspace persistence and UI, deterministic checklists, profile-fact locks, document extraction and OCR failure, preference separation, reviewed email import and duplicate prevention, recommendation lanes, live search contracts, bounded discovery, candidate persistence, reviewed imports, source history, replay protection, calendar-file generation, reminder approval, scheduled one-shot delivery, additive migration upgrades, rollback and all 24 labeled eligibility scenarios.

## Evaluation and verification

Verified locally on 5 December 2026 without making additional model or search calls:

- `uv run python -m unittest discover -s tests` — **193 tests passed**;
- `uv run ty check` — **all checks passed**;
- an invalid n8n signature was rejected with HTTP `401` before any side effect;
- a valid, explicitly approved signed request was accepted with HTTP `202`;
- the resulting n8n execution created exactly one demo Calendar event and sent one matching demo Gmail message;
- the current working tree scan found no committed `.env`, credential file, personal email address, n8n webhook URL or webhook secret.

The n8n receiver's duplicate filter was verified before Google actions were enabled. Repeating a real Google side-effect test was intentionally skipped to conserve credits and avoid duplicate demo messages; this remains a manual release check. The core demo remains deterministic and usable with every optional provider disabled.

## AI, automation and data disclosure

- **Gemini:** public-source extraction sends public text. Optional document/profile-fact processing sends only the previewed request after explicit consent. Saving extracted facts and approving drafts remain separate review steps.
- **Olostep:** optional bounded search for candidate official URLs; fixture and approved-seed fallbacks remain available.
- **n8n:** optional external-action workflow after exact human approval; it verifies the signed payload, deduplicates it, then uses demo Google credentials for Calendar and Gmail.
- **Deterministic Python services:** eligibility, ranking, deadline handling, persistence, approval state and claim validation are not delegated to a model.
- **Data:** the bundled profile and 24 catalog opportunities are synthetic. Live discovery uses public official pages. Demo documents, mailbox content and Google accounts must not contain real personal data.

## Target MVP outcome

The implemented milestone lets a student edit a synthetic demo profile, extract quote-backed facts from a document, confirm special preferences, browse a curated catalog, understand eligibility and relevance, inspect evidence, search approved sources, review/import candidates from pages or email, save opportunities, track an application checklist, download a reviewed deadline file and approve an exact reminder payload. Only a separate opt-in delivery step may cross the external-action boundary; the verified n8n demo then creates one calendar event and sends one email using demo-only Google credentials.

Direct Gmail mailbox access, app-owned Google OAuth/token storage, changed-deadline event updates and Crustdata enrichment remain future work. Automatic reminder dispatch relies on the host scheduler invoking the one-shot worker; the current Google actions remain an n8n-hosted workflow, not direct integrations in the Streamlit application.

## Planning documents

- [product.md](product.md) — product definition, MVP scope, requirements and success measures
- [architecture.md](architecture.md) — system boundaries, components, data model and technical decisions
- [design.md](design.md) — information architecture, screens, interaction states and visual direction
- [rules.md](rules.md) — product, safety, data, engineering and hackathon rules
- [tasks.md](tasks.md) — implementation backlog and deadline-oriented delivery plan
- [setup.md](setup.md) — environment setup and service-account checklist
- [docs/google-oauth.md](docs/google-oauth.md) — boundary between the demo n8n actions and future direct Gmail/Calendar integration
- [docs/n8n-reminders.md](docs/n8n-reminders.md) — signed reminder contract, verified n8n workflow and receiver example
- [docs/email-candidate-collector.md](docs/email-candidate-collector.md) — planned label-filtered Gmail collection, signed candidate sync, review queue and official-source verification

## Proposed stack

- Python 3.12+
- Streamlit for the hackathon interface
- SQLite behind a repository layer for the local demo
- Pydantic 2 schemas for validated structured data
- A provider-neutral LLM adapter for extraction and drafting
- Deterministic Python rules for eligibility, ranking and preferences
- One replaceable live-search adapter for permitted public-web discovery and extraction, using Olostep
- Optional signed n8n workflow for approved reminder delivery, demo Calendar creation and demo Gmail sending; durable scheduling remains future work

The app uses Streamlit, Pydantic and Python's sqlite3; Live sources additionally uses google-genai, python-dotenv and httpx; document import uses pypdf, python-docx, pypdfium2 and pytesseract. uv.lock records exact versions. The interface uses Streamlit's native navigation, responsive containers and project theme. Local document/email review, `.ics` download and optional signed n8n delivery are implemented. n8n owns the demo Google credentials and downstream Calendar/Gmail nodes; direct application OAuth and Crustdata remain future work.

## Next milestone

After the hackathon, implement the documented [email candidate collector](docs/email-candidate-collector.md) in small slices: a label-filtered n8n demo-account collector, a separately signed candidate-sync webhook, a local review queue, official-source comparison and confirmed import. The current reminder workflow stays separate and unchanged. Direct Gmail incremental sync and app-owned Google Calendar create/update remain later production integrations behind the least-privilege constraints in [docs/google-oauth.md](docs/google-oauth.md). Add changed-deadline recovery, stable provider event IDs, durable idempotency storage and a durable scheduler before treating the n8n demo as a production notification service.

The fixture catalog refresh stays separate from real search. There is one discovery coordinator with explicit read-only tools; extraction, profile, eligibility and ranking remain ordinary services. LangChain, LangGraph and ADK are not required.

## Trust promise

Opportunity Hunter must:

1. Link every material eligibility claim to an official source.
2. Show when source data was retrieved and when it should be rechecked.
3. Separate deterministic facts from model-generated suggestions.
4. Never invent profile facts, qualifications or achievements.
5. Never submit an application, send an external message or create a calendar event without explicit approval.
6. Use only open or synthetic demo data for the hackathon.

## Hackathon delivery target

Homingo Hackathon Edition 01 submissions close on **6 December 2026 at 11:59 pm IST**. The required submission artifacts are a public GitHub repository with README/setup steps and a short working demo video. Deployment and a pitch deck are optional.

## External references

- [Homingo Hackathon Edition 01](https://hackathon.homingo.co.in/hackathons/edition-01)
- [Homingo prizes and sponsor perks](https://hackathon.homingo.co.in/prizes)
- [Olostep API endpoints](https://www.olostep.com/api-endpoints)
- [n8n documentation](https://docs.n8n.io/)
- [Crustdata API documentation](https://crustdata.com/api-documentation)
- [Keploy documentation](https://keploy.io/docs/)

## Repository state

The repository is prepared for public hackathon review under the MIT License. Source code, tests, fixtures, documentation and curated README screenshots are versioned; local databases, credentials, virtual environments, generated screenshots and previews are excluded by `.gitignore`. Repository visibility and public video links must still be checked in a logged-out browser before submission.

Reminder timing, timezone controls and scheduler diagnostics are documented in [reminder timing verification](docs/evaluations/reminder-timing.md).
