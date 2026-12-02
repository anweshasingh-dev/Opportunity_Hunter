# Opportunity Hunter

Opportunity Hunter is an evidence-backed opportunity discovery and application-planning tool for students, researchers and professionals. It supports internships, jobs, research conferences, learning opportunities, scholarships, hackathons, fellowships, grants and competitions.

> Status: the offline catalog, deterministic eligibility, relevance ranking, bounded live discovery, persistent candidate review and reviewed import are implemented. Application checklists, drafting and external reminders remain future milestones.

## Run the current milestone

Requires Python 3.12+ and uv. Run from the repository root:

~~~powershell
uv sync --locked
uv run streamlit run streamlit_app.py
~~~

Open the local URL printed by Streamlit, usually http://localhost:8501.

- Find opportunities: search approved official sources for internships, jobs, research conferences and learning opportunities, then review candidates before import.
- Discover: search/filter all nine catalog categories, inspect the relevance score and criterion evidence.
- Demo catalog refresh: reload and verify trusted fixtures through a bounded observe/plan/act/verify/update loop. This is not live web discovery.
- Profile: edit the synthetic applicant; Save creates a new profile version.
- Saved: add/remove bookmarks and revisit their current eligibility.
- Activity: view persisted profile, bookmark, evaluation and discovery-agent actions, including structured run steps.

The web app uses data/web_demo.db, separate from the CLI demonstration. Profile edits and bookmarks survive a browser refresh and server restart. Browsing previews eligibility without adding history; Record eligibility checks stores a full run.

Unsaved profile drafts stay in the current browser session after field changes and page navigation. Save profile is the only action that persists them to SQLite. The sidebar scenario date controls eligibility and deadlines; activity timestamps record actual action times.

## Find opportunities across approved sources

Keep your existing .env. Configure LLM_API_KEY for Gemini and OLOSTEP_API_KEY for Olostep; never paste keys into chat or commit them.

1. Restart Streamlit after backend updates, then open Find opportunities.
2. Choose internships, jobs, research conferences or learning opportunities. Inspect Queries and approved sources.
3. Choose Olostep web search, or Approved-source scan to check seed pages without a search key.
4. Click Find opportunities. Review the queued source text, category, requirements and deadlines.
5. Set the sidebar scenario date to today, confirm your review and click Import into Discover. Bookmark separately if useful.

The query planner uses selected categories and up to two verified skills/interests. Only these short query terms go to Olostep; Gemini receives public page text without the applicant profile. Search results cannot expand the approved HTTPS host/path policy. Five seed pages currently cover Google and Microsoft learning, CERN internship/graduate programmes and ICML 2027. Programme overviews are not proof of an active vacancy.

Runs allow at most four search requests, four results per query and the selected one to four pages. The default page limit is three. A 90-second between-call budget and per-request timeouts constrain the run; this is not a process watchdog. DISCOVERY_MAX_COST_USD defaults to $0.03 in conservative preflight model reservations, subject also to the per-call LLM limit. Search credits, taxes and provider billing adjustments are separate. There are no automatic retries or background searches.

In Discover, use the Imported opportunities or Saved opportunities catalog view to find these records without the demo listings. Changing views clears old search/category/status filters. Choose Show up to > All to see every match, including records beyond the first 24. After import, Open imported opportunity and View imported opportunities remain available for the current session, even when the pending queue is empty.

Pending candidates and concise run traces persist in SQLite. The same URL and text hash is not extracted or queued again, including after import or dismissal. Changed text may create another review candidate; fuzzy cross-source deduplication is not implemented. A search failure or no approved results uses curated seeds, visibly recorded in Activity. Valid partial results survive other source failures. Reviewing, importing, dismissing and navigation make no provider calls.

See [live-discovery verification](docs/evaluations/live-discovery.md) for the real-provider checks and limits.

## Extract, review and import a live source

The offline app still runs without keys. To test Gemini:

1. Copy .env.example to .env only if .env does not already exist.
2. Set LLM_API_KEY locally; use LLM_PROVIDER=gemini and LLM_MODEL=gemini-3.5-flash-lite.
3. Start or refresh the app and set the sidebar scenario date to today for live listings.
4. Open Live sources and click Fetch and extract.
5. Inspect the source quotes and the Review and import section. Choose the reviewed category and, when supported, the relevant participation deadline.
6. Check the review confirmation and click Import into Discover, then Open Discover to inspect the listing.
7. Use Save opportunity to bookmark it. The listing, source evidence and bookmark survive app restarts; Activity records the import.

Only an explicit click makes a network/model call. The source selector includes the curated Google, Microsoft, CERN and ICML seed pages. No profile data is sent. The preview stays in the browser session until explicitly imported. Import saves the reviewed listing, source snapshot, model provenance and an eligibility evaluation to SQLite, then records an Activity event. Category starts as a model suggestion and is confirmed in review. Quotes are checked for literal support, which does not establish meaning or completeness. Requirements on linked pages are not fetched. Only narrowly supported requirement and date wording is normalized by Python; unmatched requirements remain ambiguous, and incomplete/conflicting deadlines keep availability unknown. Conference paper and registration dates remain separate, with an explicit participation-path choice when multiple deadlines are recognized.

Repeated import of the same reviewed preview creates no duplicate listing, snapshot, evaluation or Activity event. New source snapshots retain history, and an older preview cannot replace a newer saved source.

Each attempt uses at most one generation request, an 18,000-byte page-text limit, 2,048 output tokens, a 25-second model HTTP timeout, no SDK retries or model tools, and a preflight token-cost estimate capped at $0.03 by default. Set LLM_MAX_COST_PER_RUN to change that limit. This is an estimate based on configured rates, not a provider billing cap; search/tool fees and taxes are excluded. Unknown model pricing fails closed.

The reader permits only curated HTTPS source URLs, checks robots.txt, rejects redirects and unsupported content, and limits response size and fetch duration. API errors and invalid evidence produce safe messages; the offline catalog and previous successful preview stay available.

The extraction smoke test is recorded in [docs/evaluations/live-extraction.md](docs/evaluations/live-extraction.md); the completed import/restart verification and normalization limits are in [docs/evaluations/reviewed-import.md](docs/evaluations/reviewed-import.md).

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
  application/                   Repository ports, matching use cases and bounded catalog/discovery coordination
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

Run uv run ty check to type-check the full repository. The 123 tests cover live search contracts, bounded discovery, candidate persistence, review UI, reviewed imports, source history, replay protection, rollback and all 24 labeled scenarios plus invalid data, every comparison operator, incomplete evidence, soft preferences, deterministic fit components, hard-failure exclusion, deadline boundaries, conference deadline selection, database reloads, version history, duplicate prevention, idempotent agent refresh and transaction rollback when an agent budget stops a run.

## Target MVP outcome

The implemented milestone lets a student edit a synthetic demo profile, browse a curated catalog, understand eligibility and relevance, inspect evidence, search approved sources, review/import candidates and save opportunities.

The target hackathon MVP additionally lets the student prepare an evidence-backed application checklist and draft, and approve reminder proposals without the system submitting anything on their behalf. These target capabilities must not be presented as implemented until their end-to-end flows and failure paths pass.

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
- One replaceable live-search adapter for permitted public-web discovery and extraction, using Olostep
- Optional n8n workflows for scheduled refreshes and reminders

The app uses Streamlit, Pydantic and Python's sqlite3; Live sources additionally uses google-genai, python-dotenv and httpx. uv.lock records exact versions. The interface uses Streamlit's native navigation, responsive containers and project theme; search and model adapters are implemented; external reminder integrations remain future work.

## Next milestone

Separate eligible/open recommendations from uncertain, closed and ineligible records, then build an application workspace with requirement checklists and verified-fact drafting. Those features are not part of the current live-discovery milestone.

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

The repository is intended for private development. Source code, tests, fixtures and documentation are versioned; local databases, credentials, virtual environments and generated previews are excluded by .gitignore. Choose a license before any public release.
