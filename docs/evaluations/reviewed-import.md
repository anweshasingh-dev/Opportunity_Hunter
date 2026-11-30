# Reviewed import verification - 30 November 2026

## Delivered behavior

Live sources can extract an approved official page, show recognized rules and deadline purposes for review, and explicitly import the result into Discover. Source quotes, retrieval metadata, original requirement/deadline text, model/prompt provenance, the reviewed category and normalization version are saved with the immutable source snapshot. Import also saves an eligibility evaluation and Activity event. Bookmarks remain a separate user action.

## Verification

- 98 automated tests pass: unit, persistence, provider contract, reviewed-import integration and Streamlit UI workflows.
- Full repository type check passes: uv run ty check. The earlier 19 diagnostics are resolved.
- The real Streamlit runtime was driven through its localhost agent API using an isolated temporary database.
- A live Gemini request extracted Google's official Machine Learning Crash Course: https://developers.google.com/machine-learning/crash-course.
- Before review confirmation, Import into Discover was disabled.
- Explicit confirmation and import produced one real listing alongside the 24 synthetic fixtures.
- Discover displayed the source evidence, review provenance and transparent fit score.
- This page supplied no extracted requirements or deadline; eligibility and application availability remained unknown.
- Saving the listing produced a bookmark in Saved.
- Repeating the same import produced an already-imported message without another generation call or duplicate rows.
- After stopping and restarting the server with the same database, the listing, source review, bookmark and Activity history were still available.
- Final runtime database counts: 25 listings, 25 source snapshots, 1 persisted eligibility evaluation, 2 Activity events and 1 bookmark.
- The user's normal web database was not used by these verification runs.

The new automated cases also cover supported rules, explicit timezone offsets, English dates, date-only or timezone-ambiguous text, conflicting deadlines, conference participation selection, open-to-all conflicts, malformed evidence, unknown model output, unconfirmed imports, source allowlisting, newer-source preservation, changed extraction payloads, immutable snapshot history, transaction rollback, profile-based eligibility, confirmation reset for a new preview, offline import after removing the model key, and fixture refresh preserving imported listings.

## Current limits

The only live approved source is the Google course page. The common schema supports all nine opportunity categories, but this milestone does not add broad search or new source coverage.

Normalization recognizes exact full-sentence forms for a few skills, enrolled students, minimum months of experience, residence, explicit open-to-all eligibility and explicit rolling applications. Named fixed deadlines require a complete date, clock time and unambiguous timezone. Unsupported wording is retained for review instead of guessed. Date-only deadlines are not converted to end-of-day timestamps.

Literal quote support does not prove completeness or correct interpretation. The reviewer must check the official page, including linked requirements when relevant. A reviewed import is not proof of eligibility. Unresolved requirements stay ambiguous; missing rules stay unknown; hard failures still disqualify.

The sidebar scenario date governs matching and deadline calculations. It starts at the synthetic demo date; set it to today for current live listings. Activity records actual action time. No reminder, calendar event, message or application is sent by importing.

## Running-server recovery

A long-running server retained an earlier WebStore class without import_preview after the backend changed. The shared presentation module now resolves the backend class at call time instead of retaining a module-level class alias. A regression test simulates replacing that backend class while presentation remains loaded. Restarting the local server loads all updated modules; saved SQLite data is retained, while an unsaved extraction preview must be fetched again. The updated suite has 98 passing tests, and the full type check passes.
