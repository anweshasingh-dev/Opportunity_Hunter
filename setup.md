# Setup

The offline web interface runs locally with synthetic data and requires no API key. Find opportunities adds bounded live discovery and a persistent review queue; Live sources offers manual extraction from approved seed pages.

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
uv run streamlit run streamlit_app.py
~~~

Open the URL shown in the terminal. Discover, Profile, Saved and Activity use a local demo database at data/web_demo.db.

For the CLI and tests:

~~~powershell
uv run opportunity-hunter
uv run python -m unittest discover -s tests -v
~~~

uv creates .venv and installs the project plus the versions in uv.lock. No activation is necessary.

Core web storage configuration comes from process environment variables. The separate Live sources feature reads LLM settings from .env:

- OPPORTUNITY_HUNTER_DB: optional SQLite path; defaults to data/web_demo.db.
- OPPORTUNITY_HUNTER_FIXTURES: optional fixture directory; defaults to fixtures.
- The sidebar scenario date defaults to 28 Nov 2026; all checks use 20:30 IST on that date.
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
- Choose a license before the repository is published.

## Model and live discovery configuration

Live sources reads LLM_PROVIDER, LLM_MODEL, LLM_API_KEY and LLM_MAX_COST_PER_RUN from [.env.example](.env.example)'s local .env counterpart. Existing process environment values take precedence. Values are read without interpolation and without updating the process environment.

Keep your existing .env. If none exists, copy .env.example, then paste your Gemini key into LLM_API_KEY. Defaults are Gemini, gemini-3.5-flash-lite and a $0.03 preflight token-cost limit per attempt. No API call happens when the page loads or reruns. Click Fetch and extract to make one bounded request.

The manual preview supports the seed pages in infrastructure/source_registry.py. Source quotes, retrieval time and estimated token usage/cost are shown. After extraction, Review and import shows supported deterministic rules and deadlines. Select the reviewed category and the relevant deadline, confirm you checked the source, then click Import into Discover. Import persists the listing, raw source, review/model provenance, eligibility check and Activity entry in one transaction. Use Save opportunity in Discover to bookmark it.

Only narrowly supported wording is normalized. Requirements that cannot be converted to rules remain ambiguous; date-only, timezone-ambiguous or conflicting deadline text keeps availability unknown. Missing published requirements still mean unknown eligibility, not open eligibility. Live search is constrained to approved official host/path scopes.

For Olostep web search, add OLOSTEP_API_KEY to your existing .env. DISCOVERY_MAX_COST_USD is optional and defaults to 0.03; it caps conservative preflight model reservations across a discovery run, while LLM_MAX_COST_PER_RUN still applies to each extraction. Search credits are billed separately. No key is required for browsing the offline catalog.

Open Find opportunities, select categories and inspect the planned queries, then click Find opportunities. Approved-source scan uses the same page reader and Gemini extraction without calling Olostep. Pending candidates survive refreshes and restarts. Review the fetched source and explicitly import selected candidates into Discover; importing or dismissing does not make model calls.

The four live categories are internships, jobs, research conferences and learning opportunities. Curated seeds cover CERN programmes, ICML 2027 and Google/Microsoft learning. This is narrow official-source discovery, not comprehensive coverage or a guarantee of a currently open vacancy. Five seeds are configured, and runs fetch at most the selected one to four pages.

Limits: four search calls, four results per query, 90 seconds checked between calls, bounded HTTP timeouts and no automatic retries. The model reservation is an estimate, not a provider billing cap. Activity shows queries, selected URLs, source hashes, fallback decisions, failures and usage. See docs/evaluations/live-discovery.md for verification.

Set the sidebar scenario date to today when reviewing live opportunities; the initial date remains fixed for repeatable synthetic scenarios. Importing the same reviewed preview again is idempotent. A refreshed source can create a new immutable snapshot without duplicating the listing, and an older preview cannot replace a newer source.

The original CLI does not load .env. n8n, Google OAuth and Crustdata integrations remain pending; their keys are not required for discovery. Secret values are never shown in the interface or errors.

## Service-account checklist

### Core model provider

- Select one provider only for the MVP.
- Create a restricted development key.
- Set a small usage budget.
- Never expose the key to the browser or commit it.

### Olostep — recommended first live-search candidate

The implemented adapter calls POST /v1/searches for candidate links. OfficialPageReader fetches approved pages directly; Gemini extracts the fields. Save the generated query, official URL, retrieval time, content hash and extracted fields. Cap queries, results, pages, time and credits. Never bypass logins, paywalls, access controls or site terms. Keep the adapter replaceable and preserve fixture fallback.

### n8n — useful after the core flow works

Use n8n Cloud for scheduled refresh jobs, reminder workflows or approved Gmail/Calendar actions. Keep it behind an adapter so the product still works after the promotional month. The hackathon offer is limited to a new n8n Cloud subscription and must be redeemed by 9 December 2026.

### Crustdata — future company/job enrichment

Job and internship categories are already supported by the data model. A future discovery adapter may use company/job enrichment; it does not replace official listings or eligibility sources. The participant credits shown in the dashboard are valid until the hackathon submission deadline.

### Google OAuth — optional stretch goal

- Request the least Gmail and Calendar scopes possible.
- Draft before sending.
- Require approval for every external write.
- Store tokens securely and provide revocation/deletion.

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
