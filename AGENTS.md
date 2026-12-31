# US Rule Watch agent notes

<!-- BEGIN MANAGED WORKSPACE BLOCK v1 -->

## Unified workspace control plane

- This block and the `.devin` shims are generated from `E:\Developer\.devin`: change the canon there and regenerate, never the copies. This project's own instructions own its architecture and workflow.
- Never commit, print or casually read secrets, dotenv files, private keys, machine-local MCP files or token-bearing KitWright URLs.
- Get explicit approval before destructive filesystem or git operations, cloud/email/DNS mutations, purchases or publishing. Never claim verification you did not perform.

<!-- END MANAGED WORKSPACE BLOCK -->

Public-interest static site turning Federal Register rules and proposed rules
into plain-language summaries. Milestones 1 (ingestion) and 2 (summaries)
are done: the full corpus carries validated summaries. Milestone 2 uses
DigitalOcean serverless inference with the production model
`glm-5.3-flash`, chosen by bake-off. Paid calls require a model access key
(stored in the OS keyring via `usrulewatch secrets set do-model-access-key`)
and always go through the budget ledger; the monthly hard cap is $20.

## Commands

```powershell
uv sync
uv run pytest
uv run ruff check .
uv run usrulewatch backfill --days 90
uv run usrulewatch update
uv run usrulewatch review list
uv run usrulewatch report
uv run usrulewatch secrets status
uv run usrulewatch summarize --docs 100 --dry-run
uv run usrulewatch refresh-text
```

CI runs ruff, pytest (ubuntu/windows x python 3.12/3.13) and a full-history
gitleaks scan on push and pull requests.

The SQLite database and caches live in `var/` (gitignored). Tests run offline
from recorded fixtures in `tests/fixtures/`; never call the live API in unit
tests.

## Data rules that must not regress

- Dates, agencies and docket numbers come only from structured data or the
  official dates text. A model never infers them.
- `comments_close_on` can be the *reply* deadline; the dates text is
  authoritative. `effective_on` can be wrong on proposed rules.
- Neither the API `dates_text` nor the XML dates section is reliably
  complete on its own: each sometimes carries deadlines the other omits
  (2026-26192, 2026-22739). Merge both for any consumer-facing use.
- An API deadline with no corroborating date in the official text is
  never displayed — it can be wrong in the dangerous direction (public
  thinks it has more time than it does). These are flagged
  `unverified-api-deadline` for human review instead.
- Corrections (`C1-` numbers and `; Correction` titles) attach to the
  original document and never appear as separate items.
- Overrides in `overrides.toml` are human decisions; they win over
  computed values and go stale when the source hash changes.
- Re-running ingestion must never duplicate rows or repeat work.
- Summaries are cached on source hash + prompt version + model. Validation
  is the trust layer: evidence quotes must be verbatim in the source, and
  every date and number must appear in the source — counting and arithmetic
  by the model are violations, not features. Bump `PROMPT_VERSION` whenever
  the prompt or input assembly changes.

## Visual identity (applies from Milestone 3)

The site must neither look like a government site nor like a generic
AI-generated template. Specifically avoid, as seen on `fedregbrief.com`
and similar sites:

- Layout: centered or two-column marketing heroes, fake product preview
  cards, 3x2 feature-card grids, "us vs. them" comparison panels, numbered
  "how it works" cards, repeated call-to-action bands, pricing blocks.
- Components: pill eyebrow labels, paired filled/outline buttons, rounded
  cards with soft shadows, emoji or letter icons in tinted squares, tinted
  callouts with colored left borders.
- Styling: gradients, glassmorphism, glows, scroll/fade-in animations,
  sparkle icons for AI, unmodified framework themes, Inter as default face.
- Copy: slogans ("Everything you need, nothing you don't"), "decoded"/"made
  simple" phrasing, three-part taglines, filler section intros.

Instead: open on real content, build the identity around dates and the
deadline timeline, use left-aligned ruled lists, hand-written CSS, the flat
palette from the spec (white, ink `#17202A`, indigo `#3B2FB5`, marigold
`#FFC43D`, crimson `#A3123A`) used sparingly, and plain sentences about AI
use without badge styling. The user approves the design direction before
templates are built.
