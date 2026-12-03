# Signed n8n reminder delivery

## What is implemented

The app prepares a reminder proposal locally from an application checklist and
the reviewed primary deadline. Nothing is sent when the proposal is created.
After a human approves the exact message, the user can separately choose **Send
this exact message to n8n after approval**. Only then does the app make one
signed HTTPS request.

This is delivery **to n8n**, not proof that n8n sent an email or notified a
person. Any downstream step in the n8n workflow is outside this repository and
must keep its own approval and failure semantics.

Without n8n configuration, the approval remains local and the interface says so.
There is no mock sender and no background retry loop.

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
  "schema_version": "1.0",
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

The app treats any 2xx as delivered to n8n. A non-2xx, timeout, connection error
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

A changed checklist or deadline produces a different message, payload hash and
idempotency key. The previous approval cannot be reused for the new payload.

## Tests

~~~powershell
uv run python -m unittest tests.unit.test_n8n -v
uv run python -m unittest tests.integration.test_workflows -v
~~~

The tests cover exact-body signing, tamper detection, stale timestamps,
HTTPS/localhost validation, missing configuration, non-2xx responses, one
delivery attempt, failure retention and manual retry.
