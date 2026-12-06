# Direct Google OAuth, Gmail import and Calendar synchronization (future)

> **Direct application integration status: not implemented.** The Streamlit app
> does not connect to Google, read a mailbox, store Google tokens or call the
> Calendar API. The Gmail import and Calendar synchronization sections below are
> a design and review checklist for a later milestone. The shipped local flows are:
>
> - paste an email or upload one `.eml` file, review the quoted evidence, then import;
> - download a reviewed `.ics` calendar file from Applications.
>
> The hackathon demo also has an optional, separate n8n workflow. After the user
> approves the exact reminder and opts into delivery, n8n verifies the signed
> payload and uses credentials held in n8n to create a demo Calendar event and
> send the message to a fixed demo Gmail address. This does not give the app
> mailbox access and is not the future direct integration described below.
>
> Google client credentials are intentionally not configured because no
> application code reads them today. Add documented variables only when the
> direct OAuth integration is implemented.

The planned n8n email candidate collector is an intermediate option, not direct
application OAuth. n8n would hold a separate Gmail read credential, collect only
labelled/bounded messages into an untrusted buffer, and expose candidates through
a signed retrieval webhook. It still processes restricted Gmail data and must
follow the scope, verification, retention and privacy requirements below. See
[email-candidate-collector.md](email-candidate-collector.md). The current outbound
reminder credential and workflow must not be reused for mailbox collection.

## Why the first version is not OAuth

The reviewed paste/`.eml` flow proves extraction, quote validation, duplicate
prevention and approval without asking for mailbox access. It keeps the demo
local and avoids storing Google tokens, refresh tokens or email bodies from a
real account. Direct Gmail OAuth is intentionally deferred rather than simulated;
the n8n demo credential is isolated in n8n and uses a synthetic account.

## Minimum scopes

| Purpose | Scope | Why |
| --- | --- | --- |
| Read messages for reviewed import | `https://www.googleapis.com/auth/gmail.readonly` | Read message headers/body for a message the user selects. This is a restricted Gmail scope. |
| Create/update an approved calendar event on a calendar the user owns | `https://www.googleapis.com/auth/calendar.events.owned` | Least-privilege event access when the user explicitly chooses their own calendar. |
| Alternative: events in a dedicated app-created calendar | `https://www.googleapis.com/auth/calendar.app.created` | Limits access to secondary calendars the app creates and the events on them. |

The future direct mailbox-import flow must **not** request
`https://mail.google.com/`, `gmail.modify`, `gmail.compose`, `gmail.send` or broad
`calendar` access. It does not need to send or delete mail, read all calendars or
share calendars. Request scopes incrementally and only when the user enables the
corresponding feature.

The separate n8n outbound demo has a different purpose. It should use a demo
account, request only the narrow Gmail send permission and Calendar event
permission offered by the n8n credential flow, keep the recipient fixed to the
demo address, and avoid mailbox-read, label, draft-management, delete and broad
calendar-management permissions. Revoke both n8n Google connections after the
demo if they are no longer needed.

Gmail `gmail.readonly` is a **restricted** scope. Calendar event scopes are
sensitive and require OAuth app verification. Confirm the current classification
in Google's documentation before submitting:

- <https://developers.google.com/workspace/gmail/api/auth/scopes>
- <https://developers.google.com/identity/protocols/oauth2/scopes#calendar>
- <https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification>

## Google verification and CASA

A public app that requests restricted Gmail data must complete Google OAuth
verification. If the app can access restricted data from or through a server, it
must also complete an independent security assessment using the Cloud
Application Security Assessment (CASA) framework, and repeat it at least every
12 months. Plan several weeks for review; brand verification normally takes
2-3 business days, and CASA can take longer.

Before submitting:

1. Publish a public home page, privacy policy and terms link on the same domain.
2. Explain exactly which Google data is read, why a narrower scope is
   insufficient, how it is stored, how long it is retained and how it is deleted.
3. Record an unlisted demonstration video showing the consent screen, the
   requested scopes and the user-visible feature that uses each scope.
4. Declare every scope in the Google Cloud Console Data Access page.
5. Keep owner/editor contacts current so annual re-verification notices are not
   missed.
6. Do not ship a production flow that relies on the unverified-app warning or the
   test-user cap.

Personal/local testing can use the Testing publishing status with explicitly
added test users. That is not a production substitute: refresh tokens expire and
users see an unverified-app warning.

## Token handling

- Perform the OAuth exchange server-side. Never put a client secret, refresh
  token or access token in Streamlit session state, a URL, logs or the browser.
- Prefer the authorization-code flow with PKCE. Validate the `state` value and
  the exact redirect URI.
- Store tokens in an OS keychain or a dedicated secret manager, not in SQLite
  rows that are exported, backed up or committed. If a database reference is
  unavoidable, store only an opaque secret-manager key.
- Encrypt refresh tokens at rest, restrict access to the service identity, and
  rotate the client secret if exposure is suspected.
- Request offline access only when incremental sync is needed; otherwise use
  short-lived access tokens.
- Provide a visible **Disconnect Google** action that revokes the token at
  Google's revocation endpoint, deletes the stored token and removes imported
  email-derived records or clearly explains what is retained.
- Never log authorization codes, tokens, raw email bodies or message snippets.
- Use a separate Google Cloud project for development/testing and production.

## Gmail incremental sync (future)

The implementation should reuse the existing reviewed import path rather than
write directly to the catalog.

1. On the first connection, call `users.messages.list` with a narrow query (for
   example, recent messages from user-selected senders or labels), then
   `users.messages.get` with `format=full` for the selected messages.
2. Store the newest `historyId` from the sync. Never infer a history ID from a
   local clock.
3. On later runs, call `users.history.list` with `startHistoryId` and process
   only `messagesAdded`/relevant changes. Advance the stored `historyId` only
   after the batch is committed.
4. If Google returns `HTTP 404` because the history window has expired, perform a
   full sync and replace the stored cursor. Treat this as a normal recovery path,
   not a fatal error.
5. Identify a message by its Gmail message ID plus `internalDate`; use a content
   hash for change detection. Do not re-import the same message on every poll.
6. Keep email source text and evidence immutable. A newer message can create a
   new review candidate; it must not silently rewrite an approved listing.
7. Require the same review screen: title, provider, category, description,
   official link, deadline quote and requirement quotes must be confirmed before
   import. The linked official page URL remains the catalog identity, and the
   existing duplicate and older-snapshot rules apply.
8. Never send email, create drafts, label/archive messages or mark anything read.
   The app only needs read access for user-selected messages.

Gmail history records are not guaranteed forever; Google documents that they are
typically available for at least a week and may disappear sooner. A full resync
must therefore be a supported path.

## Calendar file (implemented) and direct Google Calendar sync (future)

The Applications page currently builds a download-only `.ics` file for a
reviewed, fixed primary deadline:

- stable UID: `sha256(opportunity.id + ":" + deadline.id)[:32]@opportunity-hunter.local`;
- UTC `DTSTART`/`DTEND`, 30-minute event, `SEQUENCE:0`;
- the source URL and a "verify at the source" warning in the description;
- rolling or unknown deadlines cannot be exported.

Downloading the file does not create an event anywhere. Importing it into a
calendar is an explicit user action outside the app.

A future Google Calendar integration must preserve the same safety properties:

- Create an event only after the user approves the exact event payload.
- Use a deterministic event ID derived from the opportunity and deadline. Google
  event IDs must be base32hex (lowercase `a-v` and digits `0-9`, 5-1024
  characters), so map the existing UID/hash to a stable base32hex value. Store
  the mapping locally; never generate a random ID on every retry.
- Keep one event per opportunity/deadline pair. On update, use `events.patch` or
  `events.update` with `If-Match`/ETag, or a stored `updated` timestamp, so a
  stale local copy cannot overwrite a newer event.
- On a changed deadline, update the existing event and increment `sequence`
  rather than creating a second event. If the deadline becomes rolling/unknown,
  cancel or remove only the event the app created, after approval.
- Use `sendUpdates=none` by default to avoid surprise email notifications.
- If Google returns `410 Gone` for a sync token, perform a full calendar sync.
  Do not guess that an event was deleted.
- Never read, edit or delete events the app did not create.
- Treat "event created in Google Calendar" as an external action: local approval,
  exact payload hash, an idempotency key and a stored provider event ID are all
  required. A failed call must leave the local approval intact and expose a
  manual retry, never an automatic loop.

## References

- [Gmail API scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)
- [Gmail synchronization guide](https://developers.google.com/workspace/gmail/api/guides/sync)
- [Google OAuth scopes](https://developers.google.com/identity/protocols/oauth2/scopes)
- [Restricted scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)
- [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy)
- [CASA framework](https://appdefensealliance.dev/casa)
