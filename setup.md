# Setup

> Account privacy update: the web app defaults to OIDC sign-in. Configure .streamlit/secrets.toml using [the example](.streamlit/secrets.example.toml). Each signed-in account has its own database and an empty initial profile; the old shared web_demo.db is never attached to a new account. For offline synthetic use, explicitly select demo mode as below. Document parsing is local by default; Gemini and AI drafting require preview and consent. See [account privacy and storage](docs/account-privacy.md) for storage paths, legacy data, consent, demo-session persistence and reminder delivery limits.

The offline web interface runs locally with synthetic data and requires no API key. Find opportunities adds bounded live discovery and a persistent review queue; Live sources offers manual extraction from approved seed pages. Documents, Preferences and Email import add reviewed local ingestion; Applications adds a downloadable `.ics` file and approval-gated reminders with optional signed n8n delivery. The verified demo n8n workflow can create a Google Calendar event and send the reviewed message through Gmail using demo-only credentials. Direct Google OAuth and mailbox access inside the application are not implemented.

## Local prerequisites

- Git
- Python 3.12 or newer
- uv (the project's dependency and virtual-environment workflow)
- A modern browser
- Optional Docker only if a later integration requires it

## Run the current milestone

Run these commands from the project root in PowerShell:

~~~powershell
uv sync --locked
$env:OPPORTUNITY_HUNTER_AUTH_MODE = "demo" # Synthetic, isolated browser session
uv run streamlit run streamlit_app.py
~~~

Open the URL shown in the terminal. Discover, Profile, Documents, Preferences, Email import, Saved, Applications and Activity use an isolated account database beneath data/web_demo_accounts (see account privacy documentation).

For the CLI and tests:

~~~powershell
uv run opportunity-hunter
uv run python -m unittest discover -s tests -v
~~~

uv creates .venv and installs the project plus the versions in uv.lock. No activation is necessary.

Core web storage configuration comes from process environment variables. The separate Live sources feature reads LLM settings from .env:

- OPPORTUNITY_HUNTER_DB: base storage path; defaults to data/web_demo.db. The web app derives separate account databases under data/web_demo_accounts and never opens that legacy file.
- OPPORTUNITY_HUNTER_FIXTURES: optional fixture directory; defaults to fixtures.
- Demo accounts alone show a scenario date (28 Nov 2026 at 20:30 Asia/Kolkata). Live accounts use real current time. Reminder delivery always uses actual time. The sidebar display timezone is saved per account and changes presentation only.
- The CLI continues to use its own database at data/opportunity_hunter.db.
- Stop the local web server with Ctrl+C in its terminal.

After changing backend class interfaces, data models or dependencies, stop and restart Streamlit with the launch command above. A browser refresh can retain older Python imports in a running server. SQLite data stays saved; an unsaved live preview needs to be extracted again after a restart.

Type-check the full repository with:

~~~powershell
uv run ty check
~~~

- Use --category internship, job, research_conference, learning or another supported category to filter.
- Use --json to inspect all criterion results and evidence references.
- Use --db followed by a path to choose another local database.
- Use --fixtures followed by a directory to load another synthetic fixture set.
- The demo uses a fixed evaluation time; use --as-of with a timezone-aware timestamp to override it.
- Running the command again reloads SQLite data, preserves existing records and bookmarks, and adds evaluations.
- The repository is licensed under MIT; retain the copyright and permission notice in redistributed copies.

## Model and live discovery configuration

Live sources reads `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` and `LLM_MAX_COST_PER_RUN` from the local `.env` file. Existing process environment values take precedence. Values are read without interpolation and without updating the process environment.

Keep your existing `.env`. If none exists, create `.env` in the project root, then add `LLM_API_KEY` with your Gemini key. Optional settings are `LLM_PROVIDER`, `LLM_MODEL`, `LLM_MAX_COST_PER_RUN`, `OLOSTEP_API_KEY`, `DISCOVERY_MAX_COST_USD`, `N8N_WEBHOOK_URL` and `N8N_WEBHOOK_SECRET`. Defaults are Gemini, `gemini-3.5-flash-lite` and a $0.03 preflight token-cost limit per attempt. No API call happens when the page loads or reruns. Click Fetch and extract to make one bounded request.

The manual preview supports the seed pages in infrastructure/source_registry.py. Source quotes, retrieval time and estimated token usage/cost are shown. After extraction, Review and import shows supported deterministic rules and deadlines. Select the reviewed category and the relevant deadline, confirm you checked the source, then click Import into Discover. Import persists the listing, raw source, review/model provenance, eligibility check and Activity entry in one transaction. Use Save opportunity in Discover to bookmark it.

Only narrowly supported wording is normalized. Requirements that cannot be converted to rules remain ambiguous; date-only, timezone-ambiguous or conflicting deadline text keeps availability unknown. Missing published requirements still mean unknown eligibility, not open eligibility. Live search is constrained to approved official host/path scopes.

For Olostep web search, add OLOSTEP_API_KEY to your existing .env. DISCOVERY_MAX_COST_USD is optional and defaults to 0.03; it caps conservative preflight model reservations across a discovery run, while LLM_MAX_COST_PER_RUN still applies to each extraction. Search credits are billed separately. No key is required for browsing the offline catalog.

Open Find opportunities, select categories and inspect the planned queries, then click Find opportunities. Approved-source scan uses the same page reader and Gemini extraction without calling Olostep. Pending candidates survive refreshes and restarts. Review the fetched source and explicitly import selected candidates into Discover; importing or dismissing does not make model calls.

The four live categories are internships, jobs, research conferences and learning opportunities. Curated seeds cover CERN programmes, ICML 2027 and Google/Microsoft learning. This is narrow official-source discovery, not comprehensive coverage or a guarantee of a currently open vacancy. Nine seeds are configured, and runs fetch at most the selected one to four pages.

Limits: four search calls, six results per query, 90 seconds checked between calls, bounded HTTP timeouts and no automatic retries. The model reservation is an estimate, not a provider billing cap. Activity shows queries, selected URLs, source hashes, fallback decisions, failures and usage. See docs/evaluations/live-discovery.md for verification.

## Documents, preferences and email import

Documents accepts `.txt`, `.md`, `.pdf`, `.docx`, `.png`, `.jpg`, `.jpeg`, `.tif` or `.tiff`, up to 10 MB. PDFs are limited to 20 pages and extracted text to 200,000 bytes. Text files, Markdown, DOCX and PDF text layers are parsed directly. Scanned PDF pages and images use Tesseract through `pytesseract`; install the system binary first, for example:

~~~powershell
brew install tesseract
~~~

Without Tesseract, OCR-dependent uploads fail with a visible message. They are not silently treated as empty or successful. Each proposal cites literal page text and must pass supported value/quote checks before confirmation. Confirmed facts retain the quote, page and filename; original uploads are not stored. Upload only synthetic or non-sensitive documents while testing.

Preferences parses narrow special-note phrasing (category priority, remote/onsite/hybrid mode, weekly hours and meeting load) into an editable draft. Confirm it to save. Preference alignment is displayed separately from eligibility and never creates a hard failure. Unstated opportunity details remain Unknown.

Email import accepts one pasted message or one `.eml` file up to 5 MB. Attachments are ignored. The app proposes quote-backed fields. Before import, use Fetch official source for review, resolve conflicting claims, select the category and confirm the official requirements. Only approved official host/path scopes can be fetched; unsupported links remain leads. The checked page is retained with the email provenance. The linked official page is the duplicate identity; re-importing the same review is idempotent. No mailbox is connected to the import flow. The separate n8n reminder workflow can send an approved message from a demo Gmail account; direct Gmail mailbox OAuth remains future work. See [docs/google-oauth.md](docs/google-oauth.md).

## Calendar files and stored reminders

External delivery below is a legacy demo-only integration. Account workspaces disable it because the receiver has a fixed demo destination. Local approval and .ics downloads remain available.

Applications offers a downloadable `.ics` file for a reviewed fixed primary deadline. It is download-only and does not create an event in Google Calendar. The stable UID is derived from the opportunity and deadline; rolling or unknown deadlines are rejected.

**Prepare reminder proposal** creates a local message from the current checklist, deadline and selected 1/3/7/14-day lead time. Review the exact subject, message, reminder time, payload hash and idempotency key, then approve or deny. Checking **Automatically email this exact message at the reminder time** arms the approved reminder; the worker sends it later without another click. Approval remains a one-time authorization for the exact message and schedule. To enable optional n8n delivery, set:

~~~dotenv
N8N_WEBHOOK_URL=https://your-n8n.example.com/webhook/opportunity-reminder
N8N_WEBHOOK_SECRET=a-long-random-shared-secret
~~~

HTTPS is required except for localhost. Then approval shows the automatic-delivery checkbox. Invoke `uv run opportunity-hunter-reminders --db data/web_demo.db --json` every five minutes with Windows Task Scheduler or the host scheduler. The worker sends one signed POST with no redirects or automatic retries; any 2xx means n8n accepted the payload, not that a person received a message. Failures keep the local approval and expose one manual retry. Output containing `"claimed": 0` and no failures means the check succeeded but nothing was due. The worker and Streamlit must use the same database path. The signature header, receiver example and idempotency rules are in [docs/n8n-reminders.md](docs/n8n-reminders.md). Without these values, reminders remain local.

The scheduler is required for automation: checking the automatic-delivery option or keeping Streamlit open does not run the worker. Make sure the Windows scheduled task is configured **and enabled** when automatic reminder email and downstream calendar creation are wanted. When that task is disabled, reminders remain stored and no n8n execution or usage is triggered.

Live accounts use current time automatically. In a synthetic demo, set its scenario date to today when reviewing live opportunities; the initial demo date remains fixed for repeatable scenarios. Importing the same reviewed preview again is idempotent. A refreshed source can create a new immutable snapshot without duplicating the listing, and an older preview cannot replace a newer source.

The original CLI does not load `.env`. Direct Google OAuth, app-owned Calendar event updates and Crustdata integrations remain pending; their keys are not required for discovery, documents, email import or local reminders. The optional n8n instance stores its own demo Google credentials separately from this repository. Secret values are never shown in the interface or errors.

## Service-account checklist

### Core model provider

- Select one provider only for the MVP.
- Create a restricted development key.
- Set a small usage budget.
- Never expose the key to the browser or commit it.

### Olostep — recommended first live-search candidate

The implemented adapter calls POST /v1/searches for candidate links. OfficialPageReader fetches approved pages directly; Gemini extracts the fields. Save the generated query, official URL, retrieval time, content hash and extracted fields. Cap queries, results, pages, time and credits. Never bypass logins, paywalls, access controls or site terms. Keep the adapter replaceable and preserve fixture fallback.

### n8n — optional approved reminder delivery

The implemented worker sends one signed HTTPS POST for a due, armed and locally approved reminder proposal. Use n8n Cloud or a self-hosted instance, protect the webhook with a long random shared secret, verify the signature and timestamp before any side effect, and store the `Idempotency-Key` so a duplicate delivery does not repeat the action. The existing n8n workflow does not need a Wait or Schedule Trigger node: the local worker waits until `remind_at`, then calls the webhook. Keep the workflow behind an adapter so the product still works without it. The hackathon offer is limited to a new n8n Cloud subscription and must be redeemed by 9 December 2026. See [docs/n8n-reminders.md](docs/n8n-reminders.md).

For the verified demo, configure the downstream workflow in this order: raw-body Webhook, signature preparation, HMAC-SHA256, constant-time verification, true/false routing, accepted/rejected webhook responses, cross-execution duplicate removal, Google Calendar event creation and Gmail message sending. Use only demo Google accounts. Select the Calendar from the authenticated account's list, keep the Gmail recipient fixed to the demo address, and grant the narrowest available Gmail send permission. Do not put Google tokens or the shared HMAC secret in workflow fields, logs, screenshots or this repository.

### n8n — planned email candidate collection

This is not configured yet and must remain separate from the reminder workflow.
Implementation will require a user-created Gmail `Opportunity Hunter` label, a
new dedicated read-only Gmail credential, an n8n Data Table, a label-filtered
collector workflow and a separately signed candidate retrieval/acknowledgement
workflow. Use a different webhook secret from reminder delivery. The existing
reminder nodes do not need to change.

Start with synthetic messages and a demo Gmail account. The collector must not
mark read, label, archive, delete, reply, send, open links or process attachments.
Review the Gmail consent screen before connecting; reading bodies uses the
restricted `gmail.readonly` scope. Detailed nodes, fields, limits, security rules
and acceptance gates are in [docs/email-candidate-collector.md](docs/email-candidate-collector.md).

### Crustdata — future company/job enrichment

Job and internship categories are already supported by the data model. A future discovery adapter may use company/job enrichment; it does not replace official listings or eligibility sources. The participant credits shown in the dashboard are valid until the hackathon submission deadline.

### Direct Google OAuth — future integration

- Gmail mailbox import and application-owned Google Calendar synchronization are not implemented.
- The shipped local flows are pasted/`.eml` email review and a downloadable `.ics` file; the optional n8n demo performs approved outbound actions with credentials stored in n8n.
- Request the least Gmail and Calendar scopes possible when these are built.
- Draft before sending, and require approval for every external write.
- Store tokens securely and provide revocation/deletion.
- Follow the verification, CASA, incremental-sync and stable-event-ID requirements in [docs/google-oauth.md](docs/google-oauth.md).

## Demo data

The hackathon rules require open or synthetic data and prohibit real people’s personal data. The demo should therefore include:

- one clearly synthetic student profile;
- 24 fictional opportunities spanning internships, jobs, research conferences, learning, scholarships, hackathons, fellowships, grants and competitions;
- at least one eligible, one ineligible, one ambiguous and one expired opportunity;
- a changed-deadline fixture for source-history and re-evaluation tests;
- no real resumes, email inboxes or private application documents.

Fixture URLs use example.org and are explicitly synthetic. Live discovery must use official source URLs and real retrieval metadata.

## Setup acceptance criteria

- A new contributor can understand the planned environment without receiving a secret.
- No required feature depends exclusively on expiring promotional credit.
- Missing optional credentials cause a visible degraded mode, not a crash.
- The eventual README contains exact install, run, test and demo commands.

Inspect worker freshness without sending: `uv run opportunity-hunter-reminders --db data/web_demo.db --status --json`. See [reminder timing verification](docs/evaluations/reminder-timing.md) for behavior and operational limits.
