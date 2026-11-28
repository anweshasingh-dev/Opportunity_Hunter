# Synthetic fixtures

Every profile, provider and opportunity in this directory is fictional. The source URLs use the reserved example.org domain as placeholders. Do not present these records as real offers or scrape their placeholder URLs.

- profiles/student_demo.json: one applicant with verified synthetic education, skills, experience, research interests and work authorization.
- opportunities/demo_opportunities.json: 24 opportunities across all nine supported categories.
- expected_evaluations.json: independently specified eligibility/availability outcomes using the fixed demo clock.
- changes/internship_deadline_changed.json: a second source snapshot that moves an internship deadline earlier.

The default evaluation timestamp is 2026-11-28T15:00:00+00:00 (20:30 IST). The fixtures never depend on the machine's current date.

Eligibility scenarios cover passes, hard failures, missing evidence, ambiguous wording, soft preferences, explicit open-to-all statements and missing published rules. Availability covers fixed, rolling, unspecified, upcoming and closed applications.

The research conference attendance fixture has an open registration deadline and a closed paper deadline. Its primary_deadline_id deliberately selects registration.

Loading validates the entire fixture set before a database transaction. Seeding uses stable IDs and does not overwrite newer records. The source repository enforces immutable snapshot IDs; use a new ID whenever requirements, deadlines or other opportunity content change.
