# Federal Register API field confirmation notes

Verified against the live API during Milestone 1 (December 2026). These are
the facts the ingestion logic depends on; re-verify before building display
or summarization on top.

## Endpoints

- Search: `GET /api/v1/documents.json` with `conditions[type][]=RULE|PRORULE`,
  `conditions[publication_date][gte|lte]`, `per_page`, `order`, `fields[]`.
- Single document: `GET /api/v1/documents/{document_number}.json`.
- Pagination follows `next_page_url`; only ~2000 results are pageable and
  counts cap at 10000, so backfill uses weekly publication-date windows.
- `conditions[comment_date][gte]` exists and works (undocumented in the
  field list but confirmed live: 219 open-comment documents on 2026-12-28).
- `conditions[publication_date][lt]` is NOT valid (400 error); use `lte`
  with the day before.
- Full-text XML at `full_text_xml_url`; preamble sections are tagged
  `SUM`, `EFFDATE` (the DATES section even in proposed rules), `ADD`,
  `FURINF`, `SUPLINF`. Section elements can be siblings of `PREAMB` rather
  than children — `SUPLINF` is outside it in every document sampled
  (M2 finding); parsers must search the document tree.

## Field semantics — the traps

- `type` in document payloads is human-readable (`Rule`, `Proposed Rule`);
  the search filter uses codes (`RULE`, `PRORULE`).
- `comments_close_on` is unreliable in three distinct ways, all observed
  in production data:
  1. It is often the *reply-comment* deadline, not the first general
     comment deadline (e.g. 2026-26380: text Feb 26 / reply Mar 29,
     API says Mar 29; same pattern in 2026-23812, 2021-18665, 2018-01404
     and many others going back to 2005).
  2. It can be wildly wrong: 2026-16083 has `comments_close_on` of
     2024-06-13 — the publication date of the withdrawn original rule.
     2026-09208 (extension notice) has the original rule's publication
     date instead of the extended deadline.
  3. It is absent on documents that do accept objections/hearing requests
     (e.g. 2026-26133) — the dates text carries the real deadline.
- `effective_on` appears on proposed rules with values that are actually
  comment deadlines (2026-26380: `effective_on` = general comment close).
  Never display it for proposed rules unless the dates text confirms it.
- The dates text itself can contain a wrong year (2026-25869: comments
  close "January 4, 2026" but published 2026-12-21; the correction
  2026-26178 confirms 2027 was meant). A comment date earlier than the
  publication date is never displayed; the document is flagged.
- Corrections come in two shapes: `C1-` prefixed document numbers with
  `correction_of` links, AND ordinarily-numbered documents with
  "correction" in the action but no machine-readable link (2026-26178
  corrects 2026-25869; the link only exists via shared-docket
  `related_documents`). Both are flagged for human review, never merged
  automatically.
- `related_documents` groups entries by docket key; `relationship_type`
  is usually null but sometimes values like `extension_of_comment_period`.
  Direction: on the extending document it points at the extended one.
- `dockets[].documents[]` carries regulations.gov comment metadata
  (`comment_url`, `comment_end_date`, `regulations_dot_gov_open_for_comment`).
  regs.gov `comment_end_date` can differ from the FR text by a day
  (2026-26227: FR Jan 22 vs regs.gov Jan 23); the FR text wins.
- "available for public comment on X" is an OPENING date, not a deadline
  (2025-11474). "The FAA must receive comments on this proposed AD by X"
  IS a deadline (130+ instances). Comment/reply deadlines joined in one
  comma clause are common ("Comments are due X, and reply comments Y").

## Ingestion consequences implemented

- Displayed comment deadline = earliest valid general-comment date parsed
  from the dates text; validity requires the date be on/after publication.
- Conflicts with the API field never change the display automatically;
  they are flagged for review with both values as evidence.
- Proximity-based date classification: the keyword closest before each
  date decides its kind (comment/reply/paperwork/effective/other).
- `overrides.toml` is the resolution mechanism; overrides pin the source
  hash they were reviewed against and go stale when upstream data changes.

## Objection deadlines have no structured representation (confirmed 2026-12-29)

The complete API field list contains exactly two date fields:
`comments_close_on` and `effective_on`. There is no objections/hearing-request
field. Objection windows on final rules (e.g. `2026-26133`, `2026-26055`)
therefore NEVER appear in structured data — full-text extraction is the only
possible source. User confirmed objection deadlines are comment-equivalent
in the "what you can do" mental model when no comment period exists.
