# Reminder timing verification - 20 December 2026

All 273 repository tests pass. Full ty check and git diff --check pass.

## Behavior

Claims compare UTC instants with exact integer-microsecond precision, including
expiry and chronological batch limits. Lead-time days mean 24 elapsed hours
across DST. Approved payloads, source offsets, hashes and keys remain unchanged
through additive migration 011.

The worker refreshes its clock before each send, rechecks expiry after database
contention and skips expired work in a slow batch. If the clock moves backwards
before IO starts, the unchanged approval is rearmed. Scheduled and manual delivery
share one atomic claim; interrupted network operations still require reviewed
recovery and receiver-side deduplication.

Live accounts use current time. Only synthetic demos expose a scenario date.
The account's saved IANA display timezone affects presentation only. Migration
011 also adds durable worker heartbeats and counters: claimed, accepted, failed,
expired, skipped, late count and maximum delay before an attempted dispatch.

Webhook acceptance remains separate from unconfirmed Gmail/Calendar delivery.
Read-only --status and --dry-run do not claim, send, migrate, write heartbeats or
create missing databases. --now is allowed only with --dry-run.

## Tests and runtime checks

New tests cover 64 combinations of stored offsets, worker offsets and boundaries.
Both offset sets are -08:00, +00:00, +05:30 and +14:00. Boundaries are one
microsecond before due, exact due, one microsecond after due and exact expiry.

Other cases cover spring/autumn DST, repeated local hours, invalid/naive clocks,
batch ordering, simultaneous workers, scheduled/manual claim races, changed
deadlines, expiry during a batch, fresh send timestamps, acceptance time,
backwards clocks, failed-run heartbeats, dry-run safety, saved timezone selection,
live-clock separation and preservation of approved payloads across upgrade.

An isolated real Streamlit instance was driven through its localhost agent API.
It verified demo-clock labelling, timezone persistence and offsets, refusal to
prepare an expired reminder, and account delivery remaining disabled. The server
logged no warnings or tracebacks and was stopped after verification.

A temporary legacy fixture database and fake sender verified a worker run. The
real CLI --status decoded its completed heartbeat and one mock acceptance.
Another status check preserved the temporary database file bytes exactly.
All temporary test data was cleaned up.

No paid provider calls, real webhook sends, Gmail messages or Calendar writes
were made.

## Host observations and limits

A read-only check of the existing legacy database found one armed reminder,
zero due reminders, one expired-but-armed reminder and no recorded heartbeat.
Expiry excludes that old record from delivery; a future authorized worker run
will disarm expired records. The Windows task named Opportunity Hunter Reminder
Worker was disabled and remains unchanged. The check did not migrate or alter
the real database.

Actual host scheduler execution and downstream delivery were not activated or
verified with a real message. Account workspaces still block the fixed-recipient
n8n workflow pending per-user destination authorization.

A heartbeat records observed activity; it does not prove a task is enabled or
an email arrived. Correct host time and an enabled scheduler remain operational
requirements. A healthy five-minute scheduler normally attempts work on its next
check; exact-second or end-to-end email arrival is not guaranteed.
