# Review, evidence and delivery safeguards — 10 December 2026

This change closes the local gaps found while preparing the learning handbook. It keeps the existing Streamlit/Python/SQLite architecture and does not add authentication, mailbox synchronization, Crustdata or application submission.

## Email candidates require an official source

Email parsing remains local. Import requires an explicit Fetch official source for review action. The reader uses the existing approved HTTPS host/path scopes, robots policy, redirect rejection and fetch limits. A link outside those scopes stays a lead and cannot enter Discover.

The backend requires a checked SourceSnapshot matching the selected URL. The title, provider, description and selected requirement/deadline quotes must occur in that official page. Conflicting claims block import rather than silently choosing the email. The user confirms the reviewed details and completeness of the official requirements.

Opportunity.verified_official_source retains the checked page, while the original email source retains its provenance. No model call is needed for this cross-check. Old email records without proof remain readable but produce unknown matching/availability and cannot supply calendar exports or reminder delivery. Reviewing a checked source can upgrade an old listing without duplicating its URL; unchanged re-fetches are idempotent.

Literal support is a narrow guarantee. It does not prove every rule on a page was found, that an approved programme page represents an active vacancy, or that arbitrary text was interpreted correctly.

## Document values keep their evidence

Newly confirmed document facts retain evidence_quote, evidence_page and evidence_file with their existing hash reference. Reconfirming evidence can add those fields in a new profile version, including when the value is unchanged. The Profile evidence table displays them after a new session. Original upload files are not stored.

domain/services/document_evidence.py applies a conservative vocabulary: exact list/text values, supported education wording and explicit numeric quantities, with unit conversion for stated experience duration. A 60-month value cannot be saved against an 18-month quote. Ambiguous ranges or unsupported wording require manual entry/confirmation in Profile. This is not a general natural-language truth detector.

Model document proposals are filtered by quote/value checks before review. Name/goals need matching quotes; structured preference suggestions must agree with what the quoted preference wording supports. Editable display-name/goals/preferences are still human-confirmed metadata rather than certified qualifications.

## Sources and application checklists stay aligned

ApplicationService.synchronize() detects a changed opportunity snapshot, rebuilds checklist items and preserves progress only for unchanged items. Changed tasks reset to their newly calculated state. The activity event includes the previous and current primary deadline. Source snapshots and old evaluation/draft revisions remain historical.

The UI resets obsolete checklist widget values when the source changes. Draft preparation rejects a workspace behind the latest source. An older approved draft remains a historical revision; a current approval needs current evidence and source.

## Draft approval means verified template content

A requirement needs a known profile field and directly matching verified fact IDs. Unknown or unrelated selections remain unsupported. Free-form edits can be saved, but they cannot become approved merely by checking a review box. Approval re-renders the current fact template and compares the actual text, including for legacy revisions.

Restore verified fact template creates a new revision from the selected verified facts. This preserves an editable draft workflow while preventing arbitrary prose from inheriting a verified badge. Automatic submission remains unavailable.

## Reminder approvals, claims and retries

New proposals bind their source snapshot into the local payload hash as well as the exact message and schedule. Reconciliation invalidates and disarms unclaimed stale pending/approved proposals when the source, primary deadline or checklist changes. Delivery checks currentness again; a worker can reject a stale item without a provider call.

Migration 010 adds delivery_claimed to reminder_proposals. Scheduled and manual delivery acquire the same durable atomic claim before network IO. The backend enforces one initial delivery attempt plus one manual retry, and reuses the same idempotency key. Date selection uses SQLite julianday comparisons so different timezone offsets compare by instant.

A crashed sender leaves the claim set. Before releasing it, the operator must stop the sender and confirm in n8n that this exact payload was not accepted. Recovery performs no send and counts the uncertain attempt, so it cannot bypass the retry limit. Already-started network operations cannot be recalled; receiver-side deduplication remains necessary.

## n8n acceptance is not downstream delivery

The UI says Accepted by n8n and explicitly leaves Gmail/Calendar delivery unconfirmed. Worker JSON retains delivered as a compatibility count and adds accepted_by_n8n and downstream_delivery: unconfirmed. A 2xx response and delivered_at represent webhook acceptance only.

No current hosted workflow was inspected or exported during this change. The recorded 5 December demo observations remain historical. Before a hosted release, its owner must verify raw-body HMAC/timestamp rejection, durable duplicate handling and visible downstream failures using a synthetic account. No workflow export or new Google success claim was fabricated.

The repository does not receive downstream delivery receipts or retain Google event IDs. Already-created Google events are not automatically reconciled after deadline changes. A result callback/provider-event synchronization would require a separate versioned receiver contract and hosted workflow change.

## Configuration and verification

Current live discovery has nine curated seeds, up to six results per query, four search calls and one to four fetched pages. Older evaluation reports preserve their original observations and explicitly identify historical limits.

Verification: 233 offline unit/integration/UI tests passed, ty check passed, and an isolated headless Streamlit instance returned ready for Discover, Profile, Documents, Email import, Applications and Activity. The server used a temporary database and disabled provider credentials; it was stopped after the check. No real email, calendar action, paid model request or scheduler change was performed. Verification opened only temporary databases, not the normal workspace database.

The new migration is applied by normal initialization when the updated app/worker next opens a database. Stop and restart any old Streamlit/worker process before using this version. The Learning Notes folder remains ignored, and the pre-existing logo and ignore rules are preserved.
