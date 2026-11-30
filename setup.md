# Setup

The offline web interface runs locally with synthetic data and requires no API key. Live sources additionally offers a Gemini extraction preview from one approved official page.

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

Type-check the interface and new service modules with:

~~~powershell
uv run ty check streamlit_app.py app_pages src/opportunity_hunter/presentation src/opportunity_hunter/infrastructure/web_store.py src/opportunity_hunter/application/catalog.py src/opportunity_hunter/application/profiles.py
~~~

- Use --category internship, job, research_conference, learning or another supported category to filter.
- Use --json to inspect all criterion results and evidence references.
- Use --db followed by a path to choose another local database.
- Use --fixtures followed by a directory to load another synthetic fixture set.
- The demo uses a fixed evaluation time; use --as-of with a timezone-aware timestamp to override it.
- Running the command again reloads SQLite data, preserves existing records and bookmarks, and adds evaluations.
- Choose a license before the repository is published.

## Planned environment variables

Live sources reads LLM_PROVIDER, LLM_MODEL, LLM_API_KEY and LLM_MAX_COST_PER_RUN from [.env.example](.env.example)'s local .env counterpart. Existing process environment values take precedence. Values are read without interpolation and without updating the process environment.

Keep your existing .env. If none exists, copy .env.example, then paste your Gemini key into LLM_API_KEY. Defaults are Gemini, gemini-3.5-flash-lite and a $0.03 preflight token-cost limit per attempt. No API call happens when the page loads or reruns. Click Fetch and extract to make one bounded request.

The current preview supports Google's Machine Learning Crash Course. Source quotes, retrieval time and estimated token usage/cost are shown. It does not import records, establish eligibility, normalize deadlines, or search arbitrary pages. Missing information stays missing.

The original CLI does not load .env. Olostep, n8n, Google OAuth and Crustdata integrations remain pending; their keys are not required for this preview. Secret values are never shown in the interface or errors.

## Service-account checklist

### Core model provider

- Select one provider only for the MVP.
- Create a restricted development key.
- Set a small usage budget.
- Never expose the key to the browser or commit it.

### Olostep — recommended optional integration

Use for permitted public-page search and extraction when curated fixtures are no longer enough. Save the official URL, retrieval time, content hash and extracted fields. Never bypass logins, paywalls, access controls or site terms.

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
