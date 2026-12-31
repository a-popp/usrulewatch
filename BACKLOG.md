# Backlog — findings from M1 review walkthrough

Items discovered during the human review of the M1 sample (December 2026).
Not yet scheduled; each notes its origin.

## Classifier gaps

1. **Past-tense deadline recitations are references, not deadlines.**
   Origin: review item 6 (`2026-22859`). Text said "The deadline for
   submitting written or electronic comments on the proposed rule *was*
   October 26, 2026" — a legitimate historical mention, but flagged as
   wrong-year-suspected. Display behavior was correct (nothing shown);
   the flag is a false positive. Clauses with past-tense framing
   ("was", "were due", "closed") should classify as `reference`.

2. **Interposed phrases defeat extraction (time-of-day, agency names).**
   Origin: review item 8 (`2026-26079`). "must be received no later than
   5 p.m. on February 22, 2027" — ordinary deadline phrasing the
   classifier missed (fell back to api-only). Handle optional time-of-day
   between the deadline keyword and the date. Same failure class from M2:
   "must be received by the U.S. Department of Labor by February 22, 2027"
   (2026-26192) — interposed agency name — classifies as `other`.

3. **Extension-notice phrasing.**
   Origin: review item 7 (`2026-26327`). "extended to February 8, 2027,
   and March 10, 2027, respectively" — comment/reply pair in
   "respectively" construction. Harder: the extension modifies deadlines
   of a *different* document on the same docket, so parsing it is only
   half the problem (see relationships item below).

## Relationships / data model

4. **Same-docket document families — MILESTONE REQUIREMENT (user decision
   2026-12-29).** Reliable correction/document merging must ship in a
   milestone; whether deterministic or AI-supplemented is TBD. Origin:
   review items 6, 7, 18. Extension notices revise deadlines of earlier
   documents without machine-readable links; corrections range from
   housekeeping to deadline-modifying. Open question: do API fields
   (docket, `citation` references, `regulation_id_numbers` — note item 16
   carries RIN `2125-AG12` for the withdrawn rule, so RINs may be a
   linking key where docket IDs fail) give reliable hints for grouping?
   The answer affects whether deadlines can be *current-state* per
   docket rather than per document.
   **Canonical test case: `2026-26357`** — a correction that really does
   change comment/reply deadlines, spread across multiple dockets where
   two reference the same pair of rule documents and a third references
   an earlier related proposal. If the merging layer handles this one
   correctly, it handles the worst case observed in the wild.

4b. **Withdrawal linkage.** Withdrawals must cancel or supersede the
   original document's displayed deadline (user confirmed 2026-12-29).
   Origin: review items 16–17. For M1 the review-flag queue is the
   accepted mitigation; proper linkage lands with item 4's merging work.

## AI-assisted extraction (user suggestion, item 8)

5. **LLM-suggested deadlines when deterministic parsing fails.**
   User floated using AI to infer/suggest comment deadlines as a backlog
   idea. Compatibility note: the core rule "a model never infers dates"
   protects *displayed* data. A suggestion layer is compatible if and
   only if suggestions feed the human review queue and become visible
   only through `overrides.toml` confirmation — never direct display.
   Evaluate after the M2 bake-off infrastructure exists.

## API field behavior (confirmed in review)

6. **`effective_on` is inconsistent, not always wrong.**
   Item 9 (`2026-26072`): both API fields were *correct* — effective
   Feb 22 matches the page, comments close Feb 5. Items 1/3: effective
   held a comment date. Conclusion: agency-dependent inconsistency;
   never trust without text confirmation, but do not treat as always
   garbage either. User hypothesis: some agencies may use effective_on
   as a comment-due field when no effective date is known.

## Open design question (raised in review, needs user decision)

7. **api-only fallback can display the *reply* deadline — the dangerous
   direction.** Item 7 displays Mar 10 (reply) when the real general
   deadline is Feb 8, because the API fallback inherited exactly the
   flaw the system was built to defend against, and there was no parsed
   text date to conflict with it. Options: (a) keep labeled fallback
   (current), (b) display nothing when unverified, (c) hybrid — display
   but with stronger warning treatment. Affects how many documents show
   any deadline at all.

## From the M2 bake-off (added during production eval)

8. **XML dates-section extraction gap.** 139 of 1903 listed documents (7%)
   have API `dates_text` but an empty extracted XML dates section
   (163/1160 overall). Undetermined whether the upstream XML lacks the
   section or `fulltext.py` misses a variant. Summarization input now uses
   API `dates_text` as primary (it is first-party data the display already
   trusts), but the extraction gap itself is uninvestigated.

9. **Models count and compute when told not to infer.** v3 failure:
   `2026-24825` headline said "14 Species" — the model counted petitions
   instead of copying a number. Grounding validation caught it (number not
   in source). v4 added a never-compute-numbers rule. Watch for subtler
   arithmetic in review.

## Summarization / display (from M2 review)

5. **Voluntary vs mandatory compliance dates.** Origin: user M2 review.
   Some rules carry both a voluntary compliance date and a mandatory
   compliance date instead of a single effective date. Not yet handled
   as a distinction; capture when the date model is next extended.

6. **XML preamble sections can be siblings of PREAMB, not children.**
   RESOLVED 2026-12-29 (parser v2). Recorded here because it explains why
   v1-v5 summaries never saw supplementary information at all: the parser
   only looked inside PREAMB, and SUPLINF is a top-level sibling in the
   wild. All 1160 cached documents were affected.

## Site features (from M2 acceptance)

7. **Public "flag this summary as incorrect" feature — no logins.**
   Origin: user direction at M2 acceptance (2026-12-31). Readers must be
   able to report a wrong summary. Since there are no accounts, genuine
   reports must be distinguished from spam and accidental clicks. Signals
   to combine (user is open to suggestions): report rate relative to page
   views, client IP address patterns, and raw report instances. Additional
   design considerations to evaluate when scheduled:
   - The site is static, so flagging needs a minimal write endpoint
     (serverless function, form backend, or similar) — this is the first
     dynamic component and affects the hosting architecture.
   - Accidental-click resistance: two-step confirm ("report sent" only
     after a second click), possibly a short required reason selection.
   - Spam resistance: per-IP rate limiting, honeypot fields,
     time-on-page minimums, report/view ratio anomaly detection, and
     never auto-changing content based on flags — flags feed the existing
     human review queue (`review_flags`) and nothing else.
   - A correction workflow already exists conceptually: flag → human
     verifies → `overrides.toml` or regeneration — wire the public flag
     into that loop rather than building a parallel one.
