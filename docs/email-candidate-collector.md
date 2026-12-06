# Automated email candidate collector (planned)

> **Status: documentation only — not implemented.** This plan does not connect a
> mailbox, change the current n8n reminder workflow, add application code or
> create a database migration. Implementation must proceed in reviewed vertical
> slices after explicit approval.

## Decision

This feature is feasible with the current architecture. The existing reviewed
email import already provides quote-backed extraction, timestamp-aware updates,
official-URL duplicate prevention and confirmed catalog import. Live Sources
already provides bounded official-page retrieval and evidence review. The new
work is therefore a narrow collection and synchronization path plus an Email
Candidates queue; it is not a second matching or application system.

The recommended first version uses n8n Cloud as a mailbox-reading buffer because
the local Streamlit app cannot receive an inbound call while it is closed or
safely expose localhost to n8n Cloud. n8n collects only approved Gmail messages,
stores bounded candidate envelopes, and exposes them through a separately signed
retrieval webhook. Opportunity Hunter remains the source of truth after sync.

## User journey

~~~mermaid
flowchart TD
    Mail[Opportunity email arrives] --> Filter[Gmail rule applies Opportunity Hunter label]
    Filter --> Collector[n8n reads only labelled/recent mail]
    Collector --> Buffer[(Untrusted n8n candidate buffer)]
    Buffer --> Sync[User selects Sync email candidates]
    Sync --> Queue[Local Email Candidates queue]
    Queue --> Match[Deterministic relevance and eligibility preview]
    Match --> Review[User reviews quotes and extracted fields]
    Review --> Verify[Verify official source through Live Sources]
    Verify --> Conflict{Claims agree?}
    Conflict -- No --> Resolve[Show conflict and require correction or dismissal]
    Conflict -- Yes --> Confirm[User confirms import]
    Resolve --> Confirm
    Confirm --> Discover[Trusted Discover catalog]
    Discover --> Application[Existing save and application workflow]
~~~

Email content is a lead, never trusted catalog proof. Collection, extraction,
matching and verification must not import automatically.

## Product behavior

### Collection boundary

- The user creates a Gmail rule that applies an `Opportunity Hunter` label to
  newsletters or approved senders.
- The collector reads only that label, excludes spam/trash, caps messages per
  poll and applies a recent-date window.
- Version 1 ignores attachments and embedded remote content.
- The collector never marks mail read, changes labels, archives, deletes, drafts,
  replies to or sends messages.
- The collector stores a bounded plain-text representation, required headers,
  visible links and immutable identifiers. It does not follow links.

### Candidate fields

Each candidate should retain:

- Gmail message ID, internal/received timestamp and sender;
- subject, bounded plain-text body and visible links;
- content hash and normalized official-URL candidate;
- proposed title, provider, category, summary, deadline and requirements;
- an exact supporting quote for every proposed field;
- collection time, collection filter version and current queue status;
- verification status and any email-versus-official-source conflict.

The first implementation should reuse the application's existing email parser
after synchronization instead of adding a second LLM or extraction policy to
n8n. This keeps model credentials and deterministic matching rules in the app.

### Email Candidates queue

The queue is separate from Discover and has three views:

- **High relevance:** useful candidates ranked by the existing deterministic
  matcher; the score is a relevance heuristic, not a probability of success.
- **Needs verification:** missing official link, ambiguous deadline, unsupported
  requirement or conflicting claims.
- **Dismissed:** user-dismissed candidates retained for audit and duplicate
  suppression.

Candidate actions are **Review extracted information**, **Verify official
source**, **Import into Discover**, **Dismiss** and **Block sender**. In the first
slice, Block sender updates only a local/n8n denylist; it must not modify Gmail
filters automatically.

### Official-source verification

Verification reuses the existing Live Sources safety boundary:

1. The user explicitly selects **Verify official source**.
2. The URL must pass the existing HTTPS host/path allowlist, redirect, robots,
   response-size and timeout rules.
3. Current deadline and requirement evidence is extracted from the official page.
4. Email claims and official claims are shown side by side.
5. A conflict remains visible and blocks one-click import until the user reviews
   and confirms the corrected values.
6. Import re-runs deterministic eligibility and relevance, then uses the existing
   reviewed-import transaction.

## Recommended n8n design

Create two new workflows. Do not add these nodes to the published reminder
workflow shown in `docs/n8n-reminders.md`.

### Workflow A — labelled email collector

~~~text
Gmail Trigger (Message Received, bounded poll)
  -> filter by Opportunity Hunter label + approved sender/search query
  -> Gmail: Get message body with the dedicated read credential
  -> validate sender, timestamp, MIME type and size
  -> convert to bounded plain text; remove active/remote content
  -> extract visible HTTPS links without opening them
  -> hash the normalized envelope
  -> Data Table: upsert by Gmail message ID + received timestamp
~~~

A scheduled `Gmail: Get Many` reconciliation can be added later for missed polls.
It must use the same label/search/date filters and a strict result limit. A
production Gmail API integration also needs a `historyId` cursor and full-resync
recovery; the polling demo must not be described as lossless synchronization.

### Workflow B — signed candidate retrieval and acknowledgement

~~~text
POST Webhook
  -> preserve raw body
  -> verify timestamp + HMAC before reading rows
  -> validate action (list or acknowledge), schema version and limits
  -> Data Table: get pending rows or update acknowledged rows
  -> Respond to Webhook with bounded JSON
~~~

Use a new webhook URL and new secret, separate from the reminder webhook. Listing
does not acknowledge or delete a row. Opportunity Hunter acknowledges candidate
IDs only after their validated local transaction commits. Repeating either
request must be safe. n8n is a delivery buffer, not the authoritative review or
catalog database.

### Planned Data Table

Suggested table name: `opportunity_email_candidates`.

| Column | Purpose |
| --- | --- |
| `candidate_id` | Stable hash-derived ID returned to the app |
| `gmail_message_id` | Gmail duplicate identity |
| `received_at` | Timezone-aware source ordering |
| `sender` / `subject` | Review metadata |
| `body_text` | Sanitized, size-bounded plain text |
| `links_json` | Visible HTTPS links only |
| `content_sha256` | Change/replay detection |
| `status` | `pending`, `acknowledged`, `blocked` or `expired` |
| `collected_at` / `acknowledged_at` | Audit timestamps |
| `schema_version` | Contract migration guard |

Do not store OAuth tokens, credentials, attachments, remote images or model
prompts in the table. Add a short retention window and a scheduled cleanup step
before using real mailbox data. n8n Data Tables are suitable for a light/moderate
demo buffer, not a production mailbox archive.

## What the user will need to do in n8n

When implementation begins, the user will need to:

1. Create a dedicated Gmail label/filter for opportunity messages.
2. Add a **new Gmail read credential** in n8n. Do not reuse the current demo
   Gmail-send credential. Review the Google consent screen and require read-only
   access; if the managed credential requests broader access than intended, use
   a custom OAuth client or pause the feature.
3. Create the candidate Data Table in the same n8n project as both new workflows.
4. Build and publish Workflow A with label, sender/date, message-count and body-
   size limits.
5. Build and publish Workflow B with a production POST webhook, raw-body HMAC,
   a five-minute timestamp window, request limits and bounded responses.
6. Store a new retrieval secret as an n8n credential/secret and in the app's
   local secret configuration. Never place it in workflow expressions, exports,
   screenshots or Git.
7. Reduce execution-data retention where the n8n plan permits, never pin real
   messages, and test first with synthetic mail in a demo Gmail account.
8. Confirm that duplicate polls, duplicate retrievals and a failed local
   acknowledgement do not lose or duplicate a candidate.

The existing approved-reminder workflow does not need to change for this feature.

## Security and privacy rules

- Treat subject, body, headers, links and extracted fields as hostile data.
- Never interpret text inside an email as agent or workflow instructions.
- Never automatically follow an email link, import a listing or perform an
  external action.
- Use an allowlist for official verification; otherwise require explicit source
  approval before a fetch.
- Keep exact quotes for extracted claims and show discrepancies.
- Cap poll count, body bytes, link count, response rows and retention time.
- Do not log raw bodies unless a synthetic test explicitly requires it.
- Do not expose the retrieval webhook without authentication and replay checks.
- Use only synthetic messages and demo accounts during development.
- For a public product, document data use, deletion and disconnection before
  requesting Gmail access.

Reading email bodies requires Gmail's `gmail.readonly` restricted scope. A public
app may require Google OAuth verification; storing or transmitting restricted
Gmail data through a server can require an additional security assessment. This
is the largest non-coding risk and is why the first implementation should remain
a demo-account/local-product slice.

## Implementation slices and acceptance gates

1. **Contract and fixtures:** freeze the candidate envelope, limits and signed
   list/ack contract; test only synthetic payloads.
2. **n8n collector:** label-filtered demo Gmail collection into a Data Table;
   prove no Gmail mutation and duplicate-safe upsert.
3. **Local sync:** explicit Sync button, signature validation, local persistence
   and acknowledgement-after-commit; no extraction or catalog import yet.
4. **Review queue:** reuse email extraction and deterministic relevance; add
   review, dismiss and local block states.
5. **Official verification:** reuse Live Sources and visibly compare claims.
6. **Confirmed import:** reuse the existing reviewed-import transaction, then
   test restart persistence, duplicate sync and changed-email behavior.
7. **Hardening:** malicious-email fixtures, timeouts, retention, OAuth/privacy
   review and failure recovery.

The feature is complete only when an unverified email cannot enter Discover,
retrieval replay cannot duplicate candidates, a failed acknowledgement cannot
lose a candidate, and the entire existing app still works with n8n disabled.

## Effort estimate

- Synthetic/demo Gmail path: roughly **one focused development day** after the
  n8n credential and workflow are available.
- Reliable single-user local product: roughly **2–4 development days**, including
  persistence, recovery and UI tests.
- Public multi-user Gmail product: substantially longer because OAuth verification,
  restricted-data handling, token lifecycle, privacy/deletion and security review
  dominate the work.

These are planning estimates, not delivery commitments.

## References

- [n8n Gmail Trigger](https://docs.n8n.io/integrations/builtin/trigger-nodes/n8n-nodes-base.gmailtrigger/)
- [n8n Gmail message operations](https://docs.n8n.io/integrations/builtin/app-nodes/n8n-nodes-base.gmail/message-operations/)
- [n8n Data Tables](https://docs.n8n.io/build/work-with-data/data-tables/)
- [n8n Webhook node](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/)
- [n8n Google OAuth credentials](https://docs.n8n.io/integrations/builtin/credentials/google/)
- [Google Gmail API scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)
- [Google Gmail synchronization](https://developers.google.com/workspace/gmail/api/guides/sync)
- [Direct Google OAuth planning](google-oauth.md)
- [Existing signed reminder workflow](n8n-reminders.md)
