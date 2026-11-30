# Live extraction verification - 30 November 2026

## Scope and result

The user can open Live sources, fetch Google's official Machine Learning Crash Course page, call Gemini once, and inspect evidence-bearing fields. This is an extraction preview, not general web search or a verified match.

Official page: https://developers.google.com/machine-learning/crash-course
Model: gemini-3.5-flash-lite via google-genai 3.6.1.
Prompt version: opportunity-extraction-v1.

Verified in the real Streamlit runtime through its localhost agent API using a separate temporary database:

- Page load was ready, the key-configured indicator appeared, and generation required an explicit button click.
- Fetch and extract completed successfully.
- Title: Machine Learning Crash Course.
- Category: learning (model classification).
- Provider: Google, supported by the source text Google for Developers.
- The description, title and provider quotes all occurred in the retrieved text.
- Requirements: empty; linked prerequisites were not fetched.
- Deadlines: empty; no application availability or eligibility was inferred.
- Source text size: 2,934 UTF-8 bytes.
- Source SHA-256: 550296f47f88a0dc5a2cbb0381836a5871027771c9247a552c3e67667c2b8b30.
- Usage: 804 input tokens and 171 output tokens, including reported thinking tokens.
- Estimated standard token cost: $0.0006687, not a billing receipt.
- No profile data, reminder, message, or application was sent.
- The fixture catalog was not changed.

An explicit thinking-budget option caused an invalid-argument error from the selected model. The integration now uses its default thinking configuration with a bounded output budget. Both a direct adapter call and the real app button succeeded after that change.

## Automated checks

77 tests passed across domain, persistence, provider contracts, public-source contracts and Streamlit UI workflows. The new tests cover missing credentials, configuration precedence, secret masking, unsupported model pricing, input/cost limits before a request, response truncation, invalid schemas, fabricated evidence and deadlines, sanitized SDK/network errors, robots restrictions, redirect rejection, non-HTML responses, explicit-click-only generation and preserving the previous preview after a failure.

The added modules and tests pass targeted ty checks. At this extraction-only milestone the full-repository check reported 19 diagnostics. They were subsequently resolved in the reviewed-import milestone; see reviewed-import.md.

## Limits

One official course page is a smoke test, not a quality benchmark across internships, jobs, conferences or other categories. Literal quote support does not prove that a value was interpreted correctly or that all requirements were found. The model's category is not independently validated. Preview data is session-only; it is not saved to SQLite or Activity. Deadline normalization, rule mapping, reviewed ingestion, broad discovery and Olostep integration remain pending.

Estimated costs depend on the model rates configured in the adapter and exclude taxes and tool fees. The preflight estimate is not an account-wide billing cap. Each explicit click starts another request; there is no background polling or automatic retry. No source snapshot or model answer is retained outside the temporary app session in this verification report.
