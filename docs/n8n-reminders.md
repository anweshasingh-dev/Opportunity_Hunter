# Signed n8n reminder delivery

See [the 10 December guard updates](review-guards.md) for shared manual/worker claims, enforced retry limits, source invalidation and interrupted-claim recovery. Existing 5 December observations below remain historical verification, not a fresh inspection of the hosted instance.

## What is implemented

The app prepares a reminder proposal locally from an application checklist,
the reviewed primary deadline and a chosen lead time. Nothing is sent when the
proposal is created. The exact `remind_at` time is included in the payload hash,
so changing the message or schedule requires a new approval.

After a human approves the exact message, they can arm **Automatically email
this exact message at the reminder time**. A one-shot worker claims due reminders
and makes one signed HTTPS request. The worker never sends before `remind_at` and
never retries automatically.

### What “automatic” means

Approval and automation solve different problems. Approval authorizes the exact
message, deadline and reminder time once; automation removes the need for another
click when that time arrives. An armed reminder is sent by the worker without any
further review. If the checklist, deadline or reminder time changes, the payload
hash changes and the new action needs a fresh approval.

This is delivery **to n8n**, not proof that n8n sent an email or notified a
person. Any downstream step in the n8n workflow is outside this repository and
must keep its own approval and failure semantics.

For the hackathon demo, the production n8n workflow has been configured and
verified with demo-only Google accounts. After signature verification and
cross-execution deduplication, it creates a 30-minute Google Calendar event at
the reviewed deadline and sends the reviewed subject/message through Gmail to a
fixed demo recipient. Google OAuth credentials are stored in n8n, not in this
repository or the Streamlit application. Direct mailbox import and direct
Google API integration inside Opportunity Hunter remain unimplemented.

Without n8n configuration, the approval remains local and the interface says so.
There is no mock sender or in-process background loop.

## Run the reminder worker

The worker checks the same SQLite database as the Streamlit app, sends every due
and armed reminder once, then exits:

~~~powershell
uv run opportunity-hunter-reminders --db data/web_demo.db --json
~~~

> **Required for automation:** Streamlit does not run this command in the
> background. Automatic email and downstream calendar creation work only when a
> host scheduler is configured and enabled. If the scheduled task is disabled,
> approved reminders remain stored and no webhook request or n8n execution is
> made.

Run it every five minutes with the host scheduler. On Windows Task Scheduler,
create a task with these settings:

- **Program:** `<project>\.venv\Scripts\opportunity-hunter-reminders.exe`
- **Arguments:** `--db <project>\data\web_demo.db --json`
- **Start in:** the project directory, so `.env` is found
- **Trigger:** repeat every 5 minutes indefinitely

After creating the task, confirm that its status is **Enabled**. It is safe to
disable it when automatic delivery is not wanted; local proposals and approvals
do not consume n8n executions while the worker is not running.

If `OPPORTUNITY_HUNTER_DB` points the Streamlit app at another database, use the
same path for the worker. Only one overlapping task is needed. Claiming is
atomic, so overlapping workers cannot claim the same reminder.

The worker disarms a reminder before the network call. A failed request is
recorded and requires a manual retry in the app. If the worker process is killed
after claiming but before recording delivery, the item also remains disarmed for
manual recovery; this favors duplicate prevention over silent automatic retry.

Example successful no-op output:

~~~json
{
  "claimed": 0,
  "delivered": 0,
  "failed": 0,
  "failures": []
}
~~~

This is not an error. It means the database contained no approved, armed reminder
whose `remind_at` had arrived. Confirm that the Applications page shows an armed
reminder and that Streamlit and the worker use the same database path.

## Configuration

Set both values in the local `.env` (never commit it):

~~~dotenv
N8N_WEBHOOK_URL=https://your-n8n.example.com/webhook/opportunity-reminder
N8N_WEBHOOK_SECRET=replace-with-a-long-random-shared-secret
~~~

Rules enforced by `N8NSettings`:

- the URL must be absolute HTTP(S);
- HTTPS is required except for `localhost`, `127.0.0.1` or `::1`;
- credentials in the URL and URL fragments are rejected;
- the secret must be non-empty and must not look like a placeholder
  (`paste_`, `your_`, `replace_`);
- the request timeout is 10 seconds by default (bounded to 1-30 seconds);
- redirects are not followed, and there are no automatic retries.

Generate the shared secret with a password manager or, for example,
`openssl rand -hex 32`.

## Request contract

Headers:

| Header | Value |
| --- | --- |
| `Content-Type` | `application/json` |
| `X-Opportunity-Hunter-Signature` | `sha256=<hex HMAC>` |
| `X-Opportunity-Hunter-Timestamp` | Unix seconds, as a string |
| `Idempotency-Key` | stable proposal key |
| `X-Opportunity-Hunter-Event` | `reminder.approved` |

The body is compact, sorted-key JSON. Example shape:

~~~json
{
  "deadline_at": "2026-12-15T23:59:00+05:30",
  "deadline_id": "deadline-example",
  "idempotency_key": "reminder:<workspace>:<deadline>:<hash-prefix>",
  "message": "Application: Example Scholarship\nProvider: Example Foundation\nDeadline: Applications — 2026-12-15T23:59:00+05:30\nChecklist: 1 missing, 2 ready, 3 completed.\nRemaining items:\n- Transcript (ready)\n- Recommendation letter (missing)\nSource: https://example.org/scholarship\nPrepared locally. Verify the source before applying.",
  "opportunity_id": "example-scholarship",
  "payload_hash": "<sha256 hex>",
  "proposal_id": "<uuid>",
  "remind_at": "2026-12-12T23:59:00+05:30",
  "schema_version": "1.1",
  "subject": "Reminder: Example Scholarship — Applications",
  "workspace_id": "<uuid>"
}
~~~

The payload deliberately excludes profile facts, email bodies, resumes, tokens
and credentials. The message can include checklist item labels and the public
source URL because the user reviewed them in the proposal.

## Signature verification

The signature is HMAC-SHA256 over:

~~~text
<timestamp>.<exact raw request body bytes>
~~~

and is sent as `sha256=` followed by the lowercase hex digest. The timestamp is
the Unix time in seconds. The receiver must reject a timestamp more than 300
seconds away from its own clock (the default tolerance in
`verify_webhook_signature`). Compare signatures in constant time.

The receiver **must verify the raw body bytes**. Do not parse JSON and
re-serialize it before checking the signature: key order, whitespace and number
formatting may change the bytes.

A tested Python receiver helper is available in the repository:

~~~python
from datetime import datetime, timezone
from opportunity_hunter.infrastructure.n8n import (
    IDEMPOTENCY_HEADER,
    SIGNATURE_HEADER,
    TIMESTAMP_HEADER,
    verify_webhook_signature,
)

raw_body: bytes = request.get_data(cache=True)
timestamp = request.headers[TIMESTAMP_HEADER]
signature = request.headers[SIGNATURE_HEADER]

if not verify_webhook_signature(
    "the-same-shared-secret",
    timestamp,
    raw_body,
    signature,
    now=datetime.now(timezone.utc),
):
    return {"error": "invalid signature"}, 401

key = request.headers[IDEMPOTENCY_HEADER]
if seen_before(key):
    return {"status": "duplicate"}, 200
~~~

For a non-Python receiver, the equivalent Node.js check is:

~~~js
const crypto = require("crypto");

const timestamp = headers["x-opportunity-hunter-timestamp"];
const signature = headers["x-opportunity-hunter-signature"];
const expected =
  "sha256=" +
  crypto
    .createHmac("sha256", process.env.OPPORTUNITY_HUNTER_N8N_SECRET)
    .update(timestamp + ".")
    .update(rawBody) // Buffer, not a parsed object
    .digest("hex");

const fresh = Math.abs(Math.floor(Date.now() / 1000) - Number(timestamp)) <= 300;
const valid =
  fresh &&
  signature.length === expected.length &&
  crypto.timingSafeEqual(Buffer.from(signature), Buffer.from(expected));

if (!valid) {
  throw new Error("Reject the request");
}
~~~

## n8n workflow notes

The existing receiver workflow does not need a Wait or Schedule Trigger node.
The local worker performs the time check and calls n8n only when the reminder is
due. A workflow that already verifies the signature, deduplicates the request,
creates the Calendar event and sends `body.subject` / `body.message` can remain
unchanged. If it validates `schema_version`, allow `1.1`.

1. Use a **Webhook** node with the POST method.
2. Verify the signature before any side effect. Preserve the raw body if n8n's
   parsed JSON view cannot provide it; a mismatch means reject, not retry.
3. Store `Idempotency-Key` in a database, Redis or another durable store and
   return a 2xx response for a duplicate without repeating the side effect.
   The in-memory workflow execution alone is not durable enough.
4. Return a 2xx response only after the workflow has accepted responsibility. If
   n8n responds slowly, configure **Respond Immediately** and continue
   asynchronously, but only if the asynchronous failure is visible to an
   operator.
5. Do not echo the secret or full headers into logs.
6. Do not add an automatic retry inside n8n that can send the same reminder
   repeatedly. If a retry is needed, make it idempotent and explicit.

## Verified demo workflow

The n8n Cloud workflow verified on 5 December 2026 uses this sequence:

1. **Webhook** accepts `POST`, preserves the raw body and uses the production
   `opportunity-reminder` path.
2. **Prepare signature verification** reads the timestamp, signature and
   idempotency headers; rejects missing/malformed values and timestamps outside
   a five-minute window; and builds `<timestamp>.<raw body>` without
   re-serializing JSON.
3. **HMAC-SHA256** uses an n8n credential containing the same shared secret as
   the local `.env`. The secret is not stored in workflow fields or logs.
4. **Verify signature** compares the received and computed 32-byte digests with
   `timingSafeEqual` and emits one `signatureValid` boolean.
5. **If** routes invalid requests to a `401` response before any side effect.
6. The valid branch returns `202 Accepted`, then **Remove Duplicates** checks the
   stable idempotency key against previous workflow executions.
7. **Google Calendar — Create an event** uses the demo Calendar selected from
   the authenticated account's list. Start is `body.deadline_at`; end is 30
   minutes later; summary and description come from the reviewed payload.
8. **Gmail — Send a message** uses a separate demo Gmail credential, the
   narrowest available send permission and a recipient fixed to the demo
   address. Subject and text body reference the verified payload rather than
   Calendar-node output.

The accepted response intentionally occurs before the Google nodes finish so a
slow provider does not exceed the webhook timeout. Consequently, `202` means
the workflow accepted responsibility, while the n8n execution record is the
downstream success/failure record. A production version should replace this
with a durable queue, durable idempotency storage and operator alerts.

Do not export or commit the workflow with credential values. Screenshots must
redact webhook URLs, email addresses, OAuth details and secrets.

### Verification evidence

- Invalid signature: HTTP `401`; no Google node executed.
- Valid signed synthetic payload: HTTP `202`; one Calendar event and one Gmail
  message were observed in the demo accounts.
- Calendar account/ID failures produced visible failed executions and no event;
  reconnecting the demo credential, selecting the Calendar from the account
  list and publishing the corrected workflow recovered the path.
- The receiver duplicate filter was verified before Google actions were added.
  A repeated real Google side-effect test was intentionally skipped to conserve
  credits and avoid duplicate demo notifications; retain this as a manual
  release check.

The worker does not call n8n until `remind_at`. The app treats any 2xx as
delivered to n8n. A non-2xx, timeout, connection error
or redirect is a failure.

## Failure and retry semantics

On failure the app:

- keeps the local approval;
- records one delivery attempt and a sanitized error (truncated to 500
  characters);
- records an Activity event;
- makes no automatic retry.

The Applications page then offers one explicit **Retry delivery once** action
for an approved, undelivered proposal. The retry uses the same payload and the
same `Idempotency-Key`, so the receiver can recognize a duplicate.

A changed checklist, deadline or reminder time produces a different payload
hash and idempotency key. The previous approval cannot be reused.

## Tests

~~~powershell
uv run python -m unittest tests.unit.test_n8n -v
uv run python -m unittest tests.unit.test_reminders -v
uv run python -m unittest tests.integration.test_workflows -v
~~~

The tests cover exact-body signing, tamper detection, stale timestamps,
HTTPS/localhost validation, missing configuration, non-2xx responses, one
delivery attempt, failure retention and manual retry.

## Timing, heartbeat and safe diagnostics - December 2026

Account workspaces still disable the fixed-recipient n8n workflow. The worker
below is for an explicitly configured legacy demo database. Do not point it at
an account database to bypass that delivery restriction.

Reminder claims compare exact UTC instants with integer microsecond precision.
Both the due and expiry boundary use the same comparison; different stored
offsets cannot change the result. Batch limits select the earliest actual
scheduled instants. Legacy approved payloads, offsets, hashes and keys are not
rewritten by migration 011.

A lead-time day means 24 elapsed hours. Calculations go through UTC before
converting back to the source zone, including daylight-saving transitions.
Changing the display timezone never moves a deadline or reminder. The selected
IANA display timezone is saved in the account database and includes the UTC
offset when dates are displayed. Live accounts always match against current
time; the synthetic scenario-date control is confined to demo accounts.
Reminder delivery always uses actual time.

The worker samples the clock before each send, including after database
contention. It expires reminders whose deadline passes while waiting in a batch.
If the system clock moves backwards before a request starts, it rearms that
exact approval without sending early. Once network IO has started, it cannot be
recalled; receiver deduplication and manual recovery remain necessary.

Every started dispatch run records a durable heartbeat and counters in
reminder_worker_runs. A running row without completion can indicate an interrupted
worker. A failed run records a generic error code, not secrets or message text.
The report includes late_count and max_dispatch_delay_seconds, measured from
the scheduled reminder time to the start of each attempted webhook request.
These values include scheduler/batch delay; they do not measure Gmail/Calendar
delivery. An approval created inside its lead window is intentionally already
due, so a positive delay alone does not establish a bug.

Read-only operational checks, without loading provider credentials or sending:

~~~powershell
uv run opportunity-hunter-reminders --db data/web_demo.db --status --json
uv run opportunity-hunter-reminders --db data/web_demo.db --dry-run --now "2026-12-12T18:29:00+00:00" --json
~~~

Status and dry-run do not claim/disarm reminders, write heartbeats, migrate the
database, or create a missing database. Schemas too old to inspect reminder claims report that an upgrade is
needed instead. Databases predating migration 011 have no heartbeat until an
authorized worker run initializes that migration. The --now option is rejected without --dry-run, so a simulated
future date cannot trigger actual delivery. Normal dispatch always uses a fresh
real clock.

A five-minute healthy scheduler usually starts attempts on the next check; it
cannot promise exact-second email arrival. Diagnose an overdue reminder by
checking the database path, armed/due counts, the last heartbeat, task enabled
state and worker failures. A heartbeat over ten minutes old is flagged as stale.
No heartbeat is evidence of no recorded check, not proof that a task is enabled
or disabled. On Windows, inspect the actual task with Get-ScheduledTask and
Get-ScheduledTaskInfo. No scheduler setting is changed automatically.

A successful no-op still records a heartbeat. accepted_by_n8n means webhook
acceptance only; downstream_delivery remains unconfirmed. The delivered count
is retained only for compatibility.
