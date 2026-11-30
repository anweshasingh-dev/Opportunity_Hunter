# Opportunity Hunter

Opportunity Hunter is an AI-assisted opportunity and application manager for students, researchers and professionals. It supports internships, jobs, research conferences, learning opportunities, scholarships, hackathons, fellowships, grants and competitions.

> Status: the web interface, data models, synthetic fixtures, SQLite persistence, deterministic eligibility, transparent ranking and a bounded fixture discovery agent are implemented. A Gemini-powered official-page extraction preview is available under Live sources. Broad live discovery, catalog ingestion, drafting and external reminders remain future milestones.

## Run the current milestone

Requires Python 3.12+ and uv. Run from the repository root:

~~~powershell
uv sync --locked
uv run streamlit run streamlit_app.py
~~~

Open the local URL printed by Streamlit, usually http://localhost:8501.

- Discover: search/filter all categories, sort viable matches by fit and inspect the score and criterion evidence.
- Discovery agent: refresh the fixture catalog through a bounded observe/plan/act/verify/update loop.
- Profile: edit the synthetic applicant; Save creates a new profile version.
- Saved: add/remove bookmarks and revisit their current eligibility.
- Activity: view persisted profile, bookmark, evaluation and discovery-agent actions, including structured run steps.

The web app uses data/web_demo.db, separate from the CLI demonstration. Profile edits and bookmarks survive a browser refresh and server restart. Browsing previews eligibility without adding history; Record eligibility checks stores a full run.

Unsaved profile drafts stay in the current browser session after field changes and page navigation. Save profile is the only action that persists them to SQLite. The sidebar scenario date controls eligibility and deadlines; activity timestamps record actual action times.

## Try the live extraction preview

The offline app still runs without keys. To test Gemini:

1. Copy .env.example to .env only if .env does not already exist.
2. Set LLM_API_KEY locally; use LLM_PROVIDER=gemini and LLM_MODEL=gemini-3.5-flash-lite.
3. Start or refresh the app, open Live sources and click Fetch and extract.
4. Inspect the official source link, fetched time, field quotes, missing deadline/requirements, and estimated token cost.

Only an explicit click makes a network/model call. The current approved source is Google's Machine Learning Crash Course. No profile data is sent. The preview is kept in the browser session, is not added to SQLite or Discover, and does not evaluate eligibility. Category is a model classification; quotes are checked for literal support, which does not establish meaning or completeness. Requirements on linked pages are not fetched.

Each attempt uses at most one generation request, an 18,000-byte page-text limit, 2,048 output tokens, a 25-second model HTTP timeout, no SDK retries or model tools, and a preflight token-cost estimate capped at $0.03 by default. Set LLM_MAX_COST_PER_RUN to change that limit. This is an estimate based on configured rates, not a provider billing cap; search/tool fees and taxes are excluded. Unknown model pricing fails closed.

The reader permits only curated HTTPS source URLs, checks robots.txt, rejects redirects and unsupported content, and limits response size and fetch duration. API errors and invalid evidence produce safe messages; the offline catalog and previous successful preview stay available.

The live verification and limitations are recorded in [docs/evaluations/live-extraction.md](docs/evaluations/live-extraction.md).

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
  domain/models/                 Profiles, criteria, opportunities, evaluations, fit scores and agent traces
  domain/services/               Deterministic comparison, eligibility and ranking rules
  application/                   Repository ports, matching use case and bounded discovery controller
  presentation/components/       Shared opportunity cards and evidence view
  presentation/view_models/      Readable labels, filters and profile field conversions
  presentation/state.py          Transient session initialization
  infrastructure/                Fixture loader and SQLite implementations
    web_store.py                 UI facade and transaction composition
    persistence/migrations/      Versioned SQL schema
  cli.py                         Local demonstration and dependency wiring
fixtures/                        Synthetic records and expected outcomes
tests/unit/                      Model validation, eligibility and ranking
tests/integration/               Persistence and complete matching workflow
tests/ui/                        Page and widget workflows with AppTest
streamlit_app.py                 Web entry point and native navigation
app_pages/                       Thin Discover, Profile, Saved and Activity scripts
~~~

Domain logic has no dependency on SQLite, Streamlit or external providers. The application layer uses repository interfaces. The CLI wires those interfaces to concrete storage implementations.

The tests cover all 24 labeled scenarios plus invalid data, every comparison operator, incomplete evidence, soft preferences, deterministic fit components, hard-failure exclusion, deadline boundaries, conference deadline selection, database reloads, version history, duplicate prevention, idempotent agent refresh and transaction rollback when an agent budget stops a run.

## MVP outcome

A student can create a synthetic demo profile, view a curated set of opportunities, understand why each opportunity is or is not a match, inspect the official source and freshness timestamp, prepare an evidence-backed application checklist and draft, and approve reminders without the system submitting anything on their behalf.

## Planning documents

- [product.md](product.md) — product definition, MVP scope, requirements and success measures
- [architecture.md](architecture.md) — system boundaries, components, data model and technical decisions
- [design.md](design.md) — information architecture, screens, interaction states and visual direction
- [rules.md](rules.md) — product, safety, data, engineering and hackathon rules
- [tasks.md](tasks.md) — implementation backlog and deadline-oriented delivery plan
- [setup.md](setup.md) — planned environment setup and service-account checklist

## Proposed stack

- Python 3.12+
- Streamlit for the hackathon interface
- SQLite behind a repository layer for the local demo
- Pydantic 2 schemas for validated structured data
- A provider-neutral LLM adapter for extraction and drafting
- Deterministic Python rules for eligibility and ranking
- Optional Olostep adapter for permitted public-web discovery and extraction
- Optional n8n workflows for scheduled refreshes and reminders

The app uses Streamlit, Pydantic and Python's sqlite3; Live sources additionally uses google-genai, python-dotenv and httpx. uv.lock records exact versions. The interface uses Streamlit's native navigation, responsive containers and project theme; provider adapters remain a later milestone.

## Next milestone

Add a first verified live-source adapter behind the existing discovery source port. The current agent remains fixture-only, makes no model or network calls, and performs no external actions.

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

The repository is intended for private development. Source code, tests, fixtures and documentation are versioned; local databases, credentials, virtual environments and generated previews are excluded by .gitignore. Choose a license before any public release.
