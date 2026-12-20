# Account isolation and AI sharing

The web app defaults to OIDC sign-in. Configure the default provider using
.streamlit/secrets.example.toml as a template for the ignored secrets.toml.
Identity comes from Streamlit's verified OIDC claims, using issuer and subject;
email, display name, query parameters and widget values cannot select an account.
Expired or incomplete identities are refused before opening storage.

Each identity has a separate SQLite file under <configured-db-stem>_accounts/<account-key>/workspace.db.
This is the authorization boundary for profiles, profile history, preferences,
imported listings and email source text, discovery review status, evaluations,
bookmarks, application checklists, drafts, activity and reminders. Nothing private
is held in a shared Streamlit cache. Signed-in accounts start with an empty profile.
The synthetic public catalog is seeded independently in each database.

OPPORTUNITY_HUNTER_DB chooses the base location; its original database is never
assigned to a newly signed-in user. Existing legacy data remains untouched.
Back up legacy databases before any separately reviewed manual migration.
No automatic migration can establish who owns the old shared profile.

For an offline synthetic demonstration, explicitly set OPPORTUNITY_HUNTER_AUTH_MODE=demo.
Every browser session gets its own random isolated identity. Demo data survives reruns
and navigation within that session, but a new session cannot reopen it.
Use OIDC for persistence across browsers or server restarts. Demo databases need
operator retention/cleanup; this release does not run an automatic deletion job.

Documents default to local parsing even with an API key. Local means processing
on the application's server, not in the browser. Uploads/text remain in memory;
confirmed profile values and supporting quotes are persisted in the account database.

Gemini requires preparing text locally, reviewing/redacting it, inspecting the
exact bounded JSON payload, and explicitly consenting to one attempt.
Outbound document filenames are generic. Email/phone/link/labelled-address redaction
is best-effort; users can remove remaining names or addresses from the text preview.
Extraction evidence then refers to that reviewed text, rather than claiming an
unchanged original document.

Consent binds the account profile, provider, model, purpose, exact payload digest
and policy version; it expires after 15 minutes and is consumed before a provider
attempt. Changes to uploads/text/model/account require fresh approval.
A receipt records only that metadata and the approval time in Activity, never
document text. Refusing approval or selecting local mode makes no model request.
Provider failures can use the existing local fallback. A further provider attempt
requires another approval.

AI drafting also shows the exact profile-fact request and requires separate consent.
Public-source extraction still sends public page text only.
Google API terms vary by service tier: https://ai.google.dev/gemini-api/terms.
Do not describe original-file non-storage as a guarantee of provider non-retention.

The existing n8n workflow has a fixed demo Gmail recipient/calendar, so external
delivery is disabled in all account-bound web workspaces, including anonymous demos.
Local reminder approval and .ics downloads continue to work. The original local CLI
and explicit legacy demo database workflow are unchanged. Per-user provider
destination authorization must be implemented before account reminders can be sent.

Verification should cover authenticated account separation, anonymous demo separation,
cross-account IDs, login before database initialization, local processing with a key,
missing/stale/wrong-account consent, redaction, and consent reset when text changes.
Actual OIDC browser sign-in needs operator-supplied provider credentials.

## Verification - 20 December 2026

- All 249 unit, integration and Streamlit AppTest cases pass.
- Full repository ty check and git diff --check pass.
- Added checks cover signed-in identity changes, private profile/preferences/import
  storage, discovery queues, application/draft/reminder ownership, isolated demos,
  one-attempt consent, refusal, stale/changed/wrong-account requests, and redaction.
- Isolated real Streamlit instances were driven through their localhost agent API:
  two anonymous sessions used different databases and could not see each other's
  bookmarks; Documents defaulted to local processing; OIDC mode created no database
  before sign-in. Neither server logged warnings or tracebacks.
- Provider clients in tests were mocked. No paid model/search calls, webhook
  delivery, Gmail or Calendar writes were made. Existing user databases were not
  opened by validation.
- Actual OIDC redirects/provider login require operator configuration and were not
  exercised with live credentials. Account data requires persistent host storage;
  this change does not provision hosting, backups or per-user notification OAuth.
