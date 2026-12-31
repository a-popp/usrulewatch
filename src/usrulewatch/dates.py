"""Classify dates found in Federal Register ``dates`` text.

Every date mention gets a kind: ``comment``, ``reply``, ``paperwork``,
``effective``, ``meeting``, ``reference`` or ``other``. Only ``comment``
dates drive the displayed comment deadline; ``reply`` and ``paperwork``
deadlines are stored but never used as the headline date.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

MONTHS = (
    "January", "February", "March", "April", "May", "June", "July",
    "August", "September", "October", "November", "December",
)
MONTH_NUM = {name: i + 1 for i, name in enumerate(MONTHS)}

DATE_RE = re.compile(
    r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})(?:st|nd|rd|th)?,\s+(\d{4})\b"
)
FR_CITATION_RE = re.compile(r"\b\d+\s+FR\s+\d+\b")

REPLY_RE = re.compile(r"\breply\s+(?:to\s+)?(?:written\s+)?comments?\b", re.IGNORECASE)
PAPERWORK_RE = re.compile(
    r"\b(IRFA|initial regulatory flexibility|regulatory flexibility analysis|"
    r"paperwork reduction|information collection)\b",
    re.IGNORECASE,
)
EFFECTIVE_RE = re.compile(r"\beffective\b", re.IGNORECASE)
ENFORCEMENT_RE = re.compile(r"\benforc", re.IGNORECASE)
MEETING_RE = re.compile(r"\b(hearing|meeting)s?\b", re.IGNORECASE)
COMMENT_RE = re.compile(r"\b(comments?|objections?)\b", re.IGNORECASE)
DEADLINE_RE = re.compile(
    r"(on or before|no later than|\bdue\b|must be received|received by|"
    r"must be filed|must be submitted|submitted on|closing|\bdeadline\b|\buntil\b|"
    r"postmarked|\bcloses\b|\bclose on\b|must receive|filed by|\bsubmit\b|\bfile\b)",
    re.IGNORECASE,
)
PUBLISHED_RE = re.compile(r"\bpublished\b", re.IGNORECASE)


@dataclass(frozen=True)
class DateMention:
    date: date
    kind: str
    sentence: str

    def iso(self) -> str:
        return self.date.isoformat()


def _clauses(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text).strip()
    return [c.strip() for c in re.split(r"(?<=[.;])\s+", flat) if c.strip()]


# Tie-break priority when two keywords end at the same position: more specific
# public-input kinds win over generic ones.
KIND_PRIORITY = {
    "reply": 6,
    "paperwork": 5,
    "comment": 4,
    "effective": 3,
    "other": 2,   # enforcement language — a date being enforced, not a deadline
    "meeting": 1,
}


def _last_match_end(pattern: re.Pattern, text: str) -> int | None:
    end = None
    for match in pattern.finditer(text):
        end = match.end()
    return end


def _classify(clause: str, start: int) -> str:
    """Classify a date at position ``start`` within its clause.

    Proximity-based: the keyword closest before the date wins, so a clause
    like "Comments are due X, and reply comments are due Y" classifies X as
    a comment date and Y as a reply date.
    """
    backward = clause[:start]
    if FR_CITATION_RE.search(backward) or PUBLISHED_RE.search(backward):
        return "reference"

    candidates: list[tuple[int, int, str]] = []
    for kind, pattern in (
        ("reply", REPLY_RE),
        ("paperwork", PAPERWORK_RE),
        ("effective", EFFECTIVE_RE),
        ("other", ENFORCEMENT_RE),
    ):
        end = _last_match_end(pattern, backward)
        if end is not None:
            candidates.append((end, KIND_PRIORITY[kind], kind))

    # Comment deadlines need both the comment keyword and deadline phrasing;
    # "available for public comment on X" is an opening date, not a deadline.
    if DEADLINE_RE.search(backward):
        end = _last_match_end(COMMENT_RE, backward)
        if end is not None:
            candidates.append((end, KIND_PRIORITY["comment"], "comment"))

    if not candidates:
        return "other"
    candidates.sort()
    return candidates[-1][2]


def parse_date_mentions(text: str | None) -> list[DateMention]:
    """Extract and classify every month-name date in ``text``."""
    if not text:
        return []
    mentions: list[DateMention] = []
    for clause in _clauses(text):
        for match in DATE_RE.finditer(clause):
            month, day, year = match.group(1), int(match.group(2)), int(match.group(3))
            try:
                parsed = date(year, MONTH_NUM[month], day)
            except ValueError:
                continue
            mentions.append(
                DateMention(date=parsed, kind=_classify(clause, match.start()), sentence=clause)
            )
    return mentions


@dataclass(frozen=True)
class DeadlineResult:
    display_date: date | None
    status: str  # confirmed | conflict | api-only | text-only | unresolved | none
    evidence: str | None
    flag_reason: str | None  # review flag reason when human attention is needed


def select_comment_deadline(
    mentions: list[DateMention],
    api_comments_close_on: str | None,
    publication_date: str,
) -> DeadlineResult:
    """Conservative comment-deadline selection.

    - Prefer the earliest valid general-comment date in the official text.
    - A date before the publication date is invalid (wrong-year guard).
    - Conflicts with the API field are flagged but the text date is shown.
    - An API deadline with no text corroboration is never displayed: it can
      be a reply deadline, wrong in the dangerous direction. Flagged instead.
    """
    pub = date.fromisoformat(publication_date)
    comment_mentions = [m for m in mentions if m.kind == "comment"]
    valid = [m for m in comment_mentions if m.date >= pub]
    api_date = date.fromisoformat(api_comments_close_on) if api_comments_close_on else None

    if valid:
        chosen = min(valid, key=lambda m: m.date)
        if api_date is not None and api_date != chosen.date:
            return DeadlineResult(
                display_date=chosen.date,
                status="conflict",
                evidence=(
                    f"text gives {chosen.iso()} (\"{chosen.sentence}\") but "
                    f"comments_close_on is {api_date.isoformat()}"
                ),
                flag_reason="deadline-conflict",
            )
        status = "confirmed" if api_date is not None else "text-only"
        return DeadlineResult(chosen.date, status, chosen.sentence, None)

    if comment_mentions:
        # All comment dates predate publication: agency text likely has a wrong
        # year. The API fallback is unverified and can be wrong in the
        # dangerous direction, so nothing is displayed either way.
        worst = min(comment_mentions, key=lambda m: m.date)
        evidence = (
            f"comment date {worst.iso()} predates publication {publication_date}: "
            f"\"{worst.sentence}\""
        )
        return DeadlineResult(None, "unresolved", evidence, "wrong-year-suspected")

    if api_date is not None:
        # Policy: an unverified API deadline is never displayed — it can be a
        # reply deadline, wrong in the dangerous direction. Flag for review.
        evidence = (
            f"comments_close_on is {api_date.isoformat()} but no comment date "
            "found in dates text"
        )
        return DeadlineResult(None, "api-only", evidence, "unverified-api-deadline")

    return DeadlineResult(None, "none", None, None)


def select_effective_date(
    mentions: list[DateMention],
    api_effective_on: str | None,
    doc_type: str | None,
) -> DeadlineResult:
    """Effective-date selection.

    ``effective_on`` is unreliable on proposed rules: it is only trusted for
    final rules, and only text-derived dates are used otherwise.
    """
    candidates = [m for m in mentions if m.kind == "effective"]
    api_date = date.fromisoformat(api_effective_on) if api_effective_on else None
    is_rule = (doc_type or "").strip().lower() == "rule"

    if is_rule and api_date is not None:
        if any(m.date == api_date for m in candidates) or not candidates:
            return DeadlineResult(api_date, "confirmed", None, None)
        return DeadlineResult(
            api_date,
            "conflict",
            f"effective_on {api_date.isoformat()} not found among text effective dates",
            "effective-conflict",
        )

    if candidates:
        chosen = min(candidates, key=lambda m: m.date)
        return DeadlineResult(chosen.date, "text-only", chosen.sentence, None)

    return DeadlineResult(None, "none", None, None)
