# US Rule Watch

Plain-language summaries of Federal Register rules and proposed rules, built
for ordinary U.S. residents: what is changing, who it affects, and what you
can do about it.

**Status: Milestones 1 (ingestion) and 2 (summarization) complete.** The
full corpus — over a thousand rules and proposed rules — carries validated
plain-language summaries. No site or deployment yet (Milestone 3).

## Setup

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```powershell
uv sync
uv run pytest
uv run ruff check .
```

Unit tests run offline from recorded fixtures in `tests/fixtures/`. CI
(GitHub Actions) runs ruff and pytest across ubuntu/windows on Python
3.12/3.13, plus a full-history gitleaks scan.

## Operation

```powershell
uv run usrulewatch backfill --days 90   # initial load into var/usrulewatch.sqlite
uv run usrulewatch update               # new publications + recheck open items
uv run usrulewatch review list          # items needing a human decision
uv run usrulewatch review show <flag-id>
uv run usrulewatch report               # counts, conflicts, missing data
uv run usrulewatch refresh-text         # re-parse XML after parser improvements
```

Summarization uses DigitalOcean serverless inference (production model
`glm-5.3-flash`, chosen by a three-model bake-off). The model access key
lives in the OS keyring — never in files:

```powershell
uv run usrulewatch secrets set do-model-access-key   # hidden prompt, stored encrypted
uv run usrulewatch secrets status                    # where the key resolves from
uv run usrulewatch summarize --docs 100              # paid; asks before spending
uv run usrulewatch bakeoff-report                    # regenerate summary review packets
```

Every paid call goes through the budget ledger (reserve, then reconcile to
actual cost) with a $20/month hard cap. Summaries are cached on source hash
+ prompt version + model, so re-running only bills new or changed documents.
Validation is the trust layer: evidence quotes must be verbatim in the
source the model saw, and every date and number in a summary must appear in
that source — arithmetic by the model is a violation, not a feature.

The database is `var/usrulewatch.sqlite` (gitignored); extracted XML
preamble sections are cached inside it keyed by content hash. Human date and
relationship decisions live in `overrides.toml` at the repository root
(versioned — edit it to resolve review flags).

## Federal Register API: confirmed field behavior

Verified against live responses in December 2026. Field names come from
`/api/v1/documentation.json`; no API key is needed.

1. **`comments_close_on` can be the reply-comment deadline, not the first
   comment deadline.** Example: document 2026-26380 has the field set to
   March 29, 2027, but the dates text gives January 27 (paperwork analysis),
   February 26 (comments), and March 29 (reply comments). We classify every
   date in the text and show the earliest upcoming *general* comment date.
2. **`effective_on` can be wrong on proposed rules.** 2026-26380 shows
   February 26, 2027 as "effective" — actually the comment date. We only
   display an effective date when the official dates text supports it.
3. **Agency text can contain wrong years.** 2026-25869 extends a comment
   period to "January 4, 2026" but was published December 2026. We never move
   a deadline earlier than the publication date; these are flagged for review.
4. **Printing corrections (`C1-` numbers) have no abstract or dates** and link
   to the original via `correction_of` (an API URL). They are attached to the
   original document, never listed as items.
5. **Agency "; Correction" documents can have a null `correction_of`.**
   Example: 2026-26178. We detect corrections by title, action and
   `related_documents` as well.
6. **`related_documents.relationship_type` is often null** and the keying
   direction is inconsistent; later-ness is determined by publication date.
7. **regulations.gov data lags and can differ by a day** from Federal
   Register data. New documents often have empty `dockets`;
   `regulations_dot_gov_info.comment_end_date` can be one day later than
   `comments_close_on` (example: 2026-26227). It is enrichment only; when in
   conflict we show the earlier date.
8. **`conditions[comment_date][gte]` works but is undocumented.** It is used
   to find older documents still open for comment; if it ever breaks,
   ingestion falls back to windowed scanning.
9. **Pagination:** only the first 2,000 results are pageable and counts cap
   at 10,000, so all queries are split into date windows.
10. **The XML full text labels the DATES section `<EFFDATE>`** even in
    proposed rules, and sections can be *siblings* of `<PREAMB>` rather than
    children — `SUPLINF` in particular lives outside it in the wild. The
    parser searches the document tree, not just the preamble element.
11. **Neither the API `dates_text` nor the XML dates section is reliably
    complete on its own.** Each sometimes carries deadlines the other omits
    (2026-26192, 2026-22739: comment deadlines absent from the API text).
    Consumer-facing uses merge both, deduplicating by containment.
12. **Abstracts sometimes contain encoding artifacts** (e.g. `R[eacute]gional`).
    Raw values are preserved verbatim; display copies are cleaned in M3.

## Costs and recovery

Ingestion costs nothing: the Federal Register API is free and
unauthenticated. Summarization is cheap at measured rates: about **$0.0017
per document** on `glm-5.3-flash` (the entire initial corpus of ~1,000
documents cost under $2), so the $20/month cap has large headroom even with
daily updates and retries. Deployment costs and recovery procedures are
covered here once the site exists (Milestone 3+).

## License

MIT. See `LICENSE`. Federal Register source data is a work of the U.S.
government. Summaries will be labeled AI-generated, unofficial, and not legal
advice.
