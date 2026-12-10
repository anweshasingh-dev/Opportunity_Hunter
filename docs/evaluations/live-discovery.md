# Bounded live discovery verification - 1 December 2026

> Historical report. Current configuration has nine curated seeds and allows up to six results per query; the original observed run counts below are retained.

## Delivered behavior

Find opportunities searches approved official sources for internships, jobs, research conferences and learning. Queries use selected categories and at most two verified profile skills/interests. Olostep searches; the direct page reader enforces source/robots/redirect/size rules; Gemini extracts; the coordinator validates evidence and persists candidates for review. Import remains a separate confirmed action.

Five curated seeds cover Google and Microsoft learning, CERN internship/graduate programmes and ICML 2027. Learning received the real-provider verification below. Other category selection, query construction and routing are covered by automated tests; their real-provider extraction has not been verified in this milestone. Programme overviews do not establish an active vacancy or eligibility.

## Automated verification

- 120 unit, provider-contract, persistence/integration and Streamlit AppTest cases pass.
- Full-repository ty check passes.
- New cases cover verified-only queries, source URL escapes/tracking, forbidden results, search outage fallback, page/search/time/cost limits, nonfinite estimates, evidence failure, valid partial results, unchanged-source suppression, persistent import/dismiss state and atomic rollback.
- UI cases require explicit Find, keep pending items out of the catalog, permit the no-search-key fallback and verify reviewed import without duplicate generation.
- Existing 24 labeled fixture scenarios and reviewed-import regressions continue to pass.

## Real running-app verification

Used Streamlit's localhost agent API and an isolated temporary SQLite database. The user's normal catalog was not used.

1. Olostep search used the query learning course training Python SQL and the approved Google/Microsoft domains. Four links returned; three outside the permitted path scopes were rejected before fetch.
2. The approved Microsoft Learn Build and Query with Azure Database for PostgreSQL module was fetched and extracted: https://learn.microsoft.com/en-us/training/modules/build-query-azure-database-postgresql/.
3. One pending candidate was stored. The catalog retained its 24 fixtures. The run succeeded with one search, one fetch and one Gemini call; estimated model token cost was $0.0004805 against a $0.0068288 preflight reservation.
4. Repeating Find returned the same page/hash, skipped Gemini and queued no duplicate. The run made one search and one fetch, with $0 estimated model cost. Search credits remain separate.
5. Confirming review and importing added exactly one listing and source snapshot. The candidate became imported; the pending selector disappeared on the next rerun. The catalog then contained 25 listings.
6. Approved-source scan with two pages succeeded without calling Olostep. It queued Google's Machine Learning Crash Course and Microsoft Learn TensorFlow fundamentals, using two Gemini calls with combined estimated model cost $0.0013197.
7. The run database then held three discovery candidates: one imported and two pending. Three successful discovery traces were persisted.
8. After stopping and restarting Streamlit with that database, a fresh session still showed 25 catalog listings and the same two pending candidates. Loading pages made no provider calls.

The live searches/extractions were deliberately small. Estimates are application calculations, not billing statements. Unsupported requirements stayed visible for review rather than becoming verified eligibility. No application, reminder or message was sent.

## Limits

Coverage is narrow and allowlisted; the catalog schema supports nine categories, while this live path exposes four. No arbitrary URL input, broad job-board crawler, fuzzy cross-source matching, background refresh or automatic import is implemented.

Known URL/hash pairs suppress repeated generation, including after dismiss/import. New text may produce another review candidate. A reviewed candidate is not proof of complete extraction, eligibility or an open participation deadline. The sidebar scenario date still governs catalog checks; set it to today for live records.

The default run permits three pages (selectable up to four), four search calls, four results per query and $0.03 of conservative preflight model reservations. Time is checked between calls with bounded request timeouts; it is not a strict process watchdog. Search credits and taxes are outside the model estimate. Source failures preserve valid candidates; search failure/no permitted links selects curated seeds and records that choice.

## Catalog visibility recovery - 1 December 2026

A reported missing import was a browsing problem: the user's SQLite catalog already held three imported records and one bookmark, but their best-fit positions were 11, 18 and 19 (imports) and 9 (bookmark), beyond the six cards shown by default. The old display limit also stopped at 24, preventing access to all larger catalogs without another filter. Retained category/status/search filters could hide imports on returning to the list.

Discover now has explicit All, Imported, Saved and Demo views. Changing views clears old search/category/status filters, and Clear filters is available independently. Show up to now includes All, with a notice when more matches are hidden. Ranking and eligibility rules are unchanged. Saving a bookmark keeps the listing in the catalog and also makes it available on Saved.

An import now reruns the review page with a persistent session receipt and explicit buttons to open that imported listing or the imported catalog. These destinations clear incompatible filters and remove the result-count limit; the receipt survives an empty pending queue. Existing imports and bookmarks require no reimport or data repair.

Three added UI regressions cover persisted imported/saved views, a 25th record beyond the old display cap, and last-candidate import/navigation with stale filters. Provider work is mocked in those tests.

Verification after the visibility fix: all 123 tests pass, the full type check passes, and git diff --check is clean. The running app was checked through the localhost agent API using a SQLite backup of the user's catalog. Imported view displayed all three original imports; bookmarking an import in the copy exposed it on both Saved and Discover's Saved view; All displayed all 27 original records. A separately seeded fake-provider candidate verified last-item import, persistent receipt, direct detail navigation and back-to-imported-list navigation. No paid API calls were made, and the original catalog/bookmarks were not changed by these checks.
