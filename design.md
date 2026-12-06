# Product and Interface Design

## 1. Design goal

The interface should make a complex decision feel calm and inspectable. The user should always be able to answer:

- What opportunity should I look at next?
- Why does it match me?
- Which requirements are proven, failed or unknown?
- How fresh is this information?
- What is the next action?
- Is the system about to do something outside the app?

## 2. Experience principles

1. **Evidence is part of the interface.** Do not hide sources behind an “AI result.”
2. **Progress over feeds.** The product is a workflow, not an infinite listing page.
3. **Uncertainty is visible.** Unknown and ambiguous states receive clear labels and next steps.
4. **Approvals are deliberate.** Show destination, payload, consequence and expiry before approval.
5. **One primary action per region.** Avoid dashboard clutter.
6. **Calm urgency.** Deadlines are prominent without turning every card red.

## 3. Information architecture

The current build exposes Find opportunities, Discover, Live sources, Profile, Saved and Activity. The target MVP adds application follow-through only after live personalized discovery works; it does not add a separate page for every internal component.

Primary navigation:

1. **Home** — priorities, deadlines, refresh health and recent activity
2. **Discover** — searchable/filterable opportunity list
3. **Saved** — shortlisted opportunities and workflow stage
4. **Applications** — checklists, drafts and readiness
5. **Activity** — runs, source changes, approvals and errors
6. **Profile & Settings** — profile evidence, integrations and demo reset

For a hackathon-sized Streamlit app, navigation may be implemented as pages or a stable sidebar, but URLs and labels should remain predictable.

## 4. Core screens

### 4.1 Home

Purpose: orient the user in under ten seconds.

Content:

- greeting and selected demo profile;
- “best next action” card;
- deadlines in the next 7 and 14 days;
- count of fresh, stale and changed opportunities;
- application readiness summary;
- pending approvals;
- recent agent activity.

Primary action: Review best match.

### 4.2 Discover

Purpose: compare opportunities without losing trust context.

Controls:

- search;
- type filter: internship, job, research conference, learning, scholarship, hackathon, fellowship, grant or competition;
- eligibility filter;
- deadline range;
- freshness filter;
- sort by fit, deadline or recently changed.

Results are separated into user-meaningful lanes rather than mixed into one apparently confident ranking:

1. **Recommended** — eligible and currently open or rolling;
2. **Check before applying** — unknown or ambiguous eligibility;
3. **Not eligible** — at least one supported hard rule fails;
4. **Closed or stale** — not currently actionable or due for source review.

Opportunity card:

- type and provider;
- title;
- deadline with timezone;
- deadline purpose (application, paper submission, registration or enrollment);
- eligibility badge;
- relevance band or relevance score with a short reason;
- freshness/source state;
- up to three matched facts;
- Save and View evidence actions.

Do not place full descriptions or long AI summaries on cards.

### 4.3 Opportunity detail

Recommended layout:

~~~text
+--------------------------------------------------------------+
| Back | Scholarship | Official source | Retrieved 2h ago      |
| Opportunity title                            Deadline: 06 Dec |
| Provider                                     [Save] [Apply]   |
+-----------------------------+--------------------------------+
| Relevance summary           | Eligibility evidence           |
| Strong · 84 / 100 heuristic | ✓ Location: India               |
| Goal 25/25                  | ✓ Study level: undergraduate    |
| Skills 16/20                | ? Income proof: missing         |
| Readiness 12/15             | ! Age wording: ambiguous        |
+-----------------------------+--------------------------------+
| What changed / requirements / timeline / source excerpt      |
+--------------------------------------------------------------+
~~~

Required elements:

- official-source link;
- retrieval/freshness label;
- deterministic eligibility result;
- relevance breakdown, clearly labeled as a sorting heuristic rather than a probability;
- criterion evidence;
- missing information;
- source excerpt or reference;
- change history;
- explicit disclaimer that eligibility must be confirmed on the official page.

### 4.4 Application workspace

Purpose: convert interest into progress.

Sections:

- readiness meter based on checklist completion, not an opaque model score;
- requirements checklist grouped by form, document and external action;
- evidence panel;
- draft editor with inline fact references;
- unsupported-claim warnings;
- reminder proposal;
- revision history.

Primary actions:

- Resolve missing fact
- Review draft
- Prepare reminder

There is no Submit Application button in the MVP.

### 4.5 Approval drawer/dialog

Show:

- action type;
- exact recipient/destination;
- exact payload or diff;
- why the action is requested;
- affected opportunity;
- idempotency/reference ID;
- expiry;
- Approve and Deny buttons with equal clarity.

Approval is never bundled with unrelated actions.

### 4.6 Activity

Use a readable timeline:

- opportunity refreshed;
- deadline changed;
- eligibility recalculated;
- draft created/edited;
- reminder proposed/approved/denied;
- provider failure and fallback.

Each item can expand to source, inputs, concise reason and result. Do not reveal hidden chain-of-thought.

Use truthful operational names. A fixture reload is a **demo catalog refresh**, extraction is a **source extraction**, and scheduled deadline checking is a **monitoring job**. Reserve **discovery agent** for a bounded runtime that actually generates queries or selects among approved search tools.

### 4.7 Profile and evidence

Group fields into:

- education;
- location and eligibility context;
- skills and interests;
- research areas, experience and work authorization where needed;
- goals;
- portfolio evidence;
- documents/missing evidence.

Each fact shows status: verified, document-derived, user-entered or missing. The demo profile must be labeled synthetic.

## 5. Status system

| State | Label | Visual treatment | User meaning |
| --- | --- | --- | --- |
| Eligible | Eligible | Green icon + text | All supported hard rules pass |
| Ineligible | Not eligible | Red icon + text | At least one hard rule fails |
| Unknown | Need information | Gray/blue icon + text | Profile/source data is missing |
| Ambiguous | Review wording | Amber icon + text | Rule cannot be interpreted safely |
| Fresh | Verified recently | Neutral green dot + date | Source is within freshness policy |
| Stale | Recheck needed | Amber clock + date | Record is old or refresh failed |
| Changed | Source changed | Blue change icon + diff | Important official content changed |
| Pending approval | Waiting for you | Purple approval icon | No external action has run |

Never communicate state by color alone.

## 6. Visual direction

### Tone

Calm, credible and optimistic—closer to a research workspace than a social feed.

### Suggested palette

- Ink: #102A43
- Secondary text: #52677A
- Surface: #FFFFFF
- Background: #F4F7F8
- Primary teal: #087F83
- Primary hover: #06676A
- Success: #237A57
- Warning: #A45C00
- Danger: #B42318
- Info: #2667A8
- Border: #D8E2E7

Final colors must pass WCAG contrast checks in their actual combinations.

### Typography

- Use a readable sans-serif system stack.
- Keep body text at least 16 px in custom styling.
- Use no more than three heading sizes per screen.
- Use tabular numerals for dates/scores when available.

### Spacing and density

- 8 px base spacing scale.
- Cards use 16–24 px internal padding.
- Keep the content column readable on wide screens.
- Use progressive disclosure for source excerpts and run details.

## 7. Streamlit-specific interaction rules

- Store durable state in repositories, not only session state.
- Give widgets stable explicit keys.
- Preserve edits across reruns.
- Cache only safe read operations; never cache user-specific secrets or approval decisions.
- Show progress for network/model work and allow a deterministic fixture fallback.
- Avoid injecting large amounts of custom HTML/CSS.
- Keep business logic out of page files.
- Test the layout at laptop and phone widths even if desktop is the demo target.

## 8. Empty, loading and error states

### Empty Discover

Message: “No opportunities match these filters.”  
Actions: Clear filters or review missing profile facts.

### No profile facts

Message: “Add the facts used to check eligibility.”  
Action: Complete synthetic profile.

### Loading refresh

Show stages: finding official pages, extracting fields, validating records and checking changes.

For fixture mode, say “Refreshing demo catalog” rather than implying that the system searched the web.

### Source unavailable

Message: “The official page could not be refreshed. Showing the last verified snapshot from [date].”  
Actions: Retry or open official source.

### Model unavailable

Message: “Drafting is temporarily unavailable. Your matches and checklists still work.”  
Action: Continue without draft.

### Invalid/unsafe content

Message: “This source could not be safely normalized and was quarantined.”  
Action: Review source or use fixture.

## 9. Accessibility checklist

- Keyboard access to navigation, filters, cards, dialogs and approval actions.
- Visible focus indicator.
- Meaningful control labels.
- Headings in a logical hierarchy.
- Status icons paired with text.
- Charts accompanied by tabular/text summaries.
- Minimum 44 px touch target where custom controls are used.
- No motion required to understand state.
- Error messages placed near the affected control and summarized.
- Dates include timezone and a human-readable format.

## 10. Demo storyboard

Target length: 2–3 minutes.

1. Show the problem in one sentence.
2. Open Home with the synthetic profile.
3. Review the top recommendation and its eligibility evidence.
4. Open the official source/freshness panel.
5. Create an application workspace and show the checklist.
6. Generate a draft and point to fact citations plus a blocked unsupported claim.
7. Prepare and approve a reminder.
8. Trigger the changed-deadline fixture.
9. Show re-ranking, updated checklist and audit trail.
10. Show the evaluation summary and close with measurable value.

Have a fallback recording and fixture mode ready before submission day.

## 11. Copy guidelines

- Say “The source indicates…” instead of “You definitely qualify.”
- Say “Need information” instead of “Maybe eligible.”
- Say “Prepare reminder” before approval and “Reminder created” only after provider confirmation.
- Use action-oriented errors: what happened, what remains safe and what the user can do.
- Avoid anthropomorphic claims such as “I know” when the system has only inferred.
- Prefer task language such as “Find live opportunities”, “Why this matches”, “What could not be verified” and “Next action”.
- Avoid generic promotional headings such as “Your next chapter”, “possibilities” or repeated “AI-powered” labels.
- Say “relevance score” or a relevance band, never “96% likely” or language that resembles a probability of selection.
- Describe internal stages and tools plainly; do not give every service an agent persona.

## 12. Design acceptance criteria

- A first-time user can find the best match and its source within 30 seconds.
- Eligibility evidence is visible without opening a developer trace.
- Unknown and ambiguous criteria are distinguishable.
- Recommended, needs-review, ineligible and closed records are visually separated.
- Fixture refreshes and live discovery are named differently.
- The application workspace never implies that an application was submitted.
- Approval shows exact payload and consequence.
- The full demo remains understandable with external integrations disabled.

## Implemented discovery interaction - 1 December 2026

Find opportunities lets the user choose four live categories, inspect profile-informed queries and approved domains, select Olostep search or curated-source scan, and set a one-to-four-page limit. Only the Find button starts provider work. Explain separate search credits and model reservations before the action.

Successful candidates appear in a persistent review queue. Selecting a candidate reveals title, description, official link, retrieval time, fetched text and the existing requirement/category/deadline review controls. Pending items are not catalog recommendations. Import requires confirmation; dismiss hides the candidate without importing. Activity retains the run and source decisions. Partial failures leave successful candidates available.

Empty selection disables Find. Missing Gemini configuration disables extraction while the existing queue remains reviewable. Missing Olostep configuration permits approved-source scan. A source outage or unsupported output produces an inspectable failure rather than fabricated content. Programme pages are visibly described as possible overviews, not confirmed vacancies.

## Planned Email Candidates interaction

Add **Email candidates** as a review surface, not a Discover catalog filter.
The page starts with a user-triggered **Sync email candidates** action and clearly
states that synced messages are untrusted leads. Show High relevance, Needs
verification and Dismissed views. Each row names the sender, received time,
proposed opportunity, relevance explanation and verification status.

Selecting a candidate shows the original quoted evidence beside editable proposed
fields. **Verify official source** is a separate explicit action and displays
email and official claims side by side. Any deadline or requirement disagreement
uses a visible Conflict status and requires correction or dismissal. **Import
into Discover** stays disabled until review is confirmed and all blocking
conflicts are resolved. Import does not save the opportunity automatically.

When n8n is unavailable, the page preserves already-synced candidates and points
to the existing paste/`.eml` import path. Loading or navigating the page performs
no mailbox, model or page-fetch call by itself.
