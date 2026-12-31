"""Date classification tests using real Federal Register dates text."""

from datetime import date

from conftest import load_doc

from usrulewatch.dates import (
    DateMention,
    parse_date_mentions,
    select_comment_deadline,
    select_effective_date,
)


def mentions_for(number):
    return parse_date_mentions(load_doc(number).get("dates"))


def kinds(number):
    return {m.iso(): m.kind for m in mentions_for(number)}


def test_reply_and_paperwork_not_headline():
    """2026-26380: general comments Feb 26, IRFA paperwork Jan 27, replies Mar 29.

    The earliest upcoming *general* comment date is the headline; the API's
    comments_close_on (the reply deadline) conflicts and must be flagged.
    """
    k = kinds("2026-26380")
    assert k["2027-02-26"] == "comment"
    assert k["2027-03-29"] == "reply"
    assert k["2027-01-27"] == "paperwork"

    doc = load_doc("2026-26380")
    result = select_comment_deadline(
        mentions_for("2026-26380"), doc["comments_close_on"], doc["publication_date"]
    )
    assert result.display_date == date(2027, 2, 26)
    assert result.status == "conflict"
    assert result.flag_reason == "deadline-conflict"


def test_simple_comment_deadline_confirmed():
    doc = load_doc("2026-26227")
    result = select_comment_deadline(
        mentions_for("2026-26227"), doc["comments_close_on"], doc["publication_date"]
    )
    assert result.display_date == date(2027, 1, 22)
    assert result.status == "confirmed"
    assert result.flag_reason is None


def test_wrong_year_suspected():
    """2026-25869: comments close 'January 4, 2026' but published 2026-12-21.

    The date predates publication, so the year is almost certainly wrong.
    Never display it; flag for review.
    """
    doc = load_doc("2026-25869")
    result = select_comment_deadline(
        mentions_for("2026-25869"), doc["comments_close_on"], doc["publication_date"]
    )
    assert result.display_date is None or result.display_date >= date(2026, 12, 21)
    assert result.status == "unresolved"
    assert result.flag_reason == "wrong-year-suspected"


def test_fr_citation_dates_are_references():
    """2026-24698: 'withdraws the direct final rule published at 91 FR 65091
    on October 14, 2026' — the October date is a citation, not a deadline."""
    k = kinds("2026-24698")
    assert k.get("2026-10-14") == "reference"
    assert k.get("2026-12-04") == "effective"


def test_effective_date_final_rule():
    doc = load_doc("2026-26231")
    result = select_effective_date(
        mentions_for("2026-26231"), doc["effective_on"], doc["type"]
    )
    assert result.display_date == date(2027, 1, 27)
    assert result.status == "confirmed"


def test_correction_effective():
    k = kinds("2026-26178")
    assert k.get("2026-12-23") == "effective"


def test_unverified_api_deadline_is_never_displayed():
    result = select_comment_deadline([], "2027-03-01", "2027-01-01")
    assert result.display_date is None
    assert result.status == "api-only"
    assert result.flag_reason == "unverified-api-deadline"
    assert "2027-03-01" in (result.evidence or "")


def test_wrong_year_never_falls_back_to_api():
    mentions = [
        DateMention(date=date(2026, 1, 4), kind="comment", sentence="comments due January 4, 2026")
    ]
    result = select_comment_deadline(mentions, "2027-01-04", "2026-12-21")
    assert result.display_date is None
    assert result.status == "unresolved"
    assert result.flag_reason == "wrong-year-suspected"


def test_no_dates_at_all():
    result = select_comment_deadline([], None, "2027-01-01")
    assert result.display_date is None
    assert result.status == "none"


def test_prorule_effective_on_not_trusted():
    """The API's effective_on on a proposed rule reflects comment dates,
    not a real effective date — never use it for PRORULE."""
    doc = load_doc("2026-26380")
    result = select_effective_date(
        mentions_for("2026-26380"), doc["effective_on"], doc["type"]
    )
    assert result.display_date is None


def test_opening_date_not_a_deadline():
    """'available for public comment on X' is the opening date, not the deadline."""
    text = ("The draft EA will be available for public comment on June 23, 2025. "
            "To receive due consideration, written comments must be received by the "
            "BLM State Office no later than July 7, 2025.")
    mentions = parse_date_mentions(text)
    kinds = {m.iso(): m.kind for m in mentions}
    assert kinds["2025-06-23"] != "comment"
    assert kinds["2025-07-07"] == "comment"
    result = select_comment_deadline(mentions, "2025-07-07", "2025-06-23")
    assert result.display_date.isoformat() == "2025-07-07"
    assert result.status == "confirmed"


def test_faa_must_receive_phrasing():
    """'The FAA must receive comments on this proposed AD by X' — 130+ real cases."""
    mentions = parse_date_mentions("The FAA must receive comments on this proposed AD by February 5, 2027.")
    assert len(mentions) == 1
    assert mentions[0].kind == "comment"


def test_comma_joined_reply_clause():
    """One clause with both dates: proximity must separate comment from reply."""
    mentions = parse_date_mentions(
        "Comments are due on or before December 23, 2026, and reply comments "
        "are due on or before January 7, 2027."
    )
    kinds = {m.iso(): m.kind for m in mentions}
    assert kinds["2026-12-23"] == "comment"
    assert kinds["2027-01-07"] == "reply"


def test_submit_comments_by():
    mentions = parse_date_mentions(
        "Submit comments by March 1, 2027. Comments received after this date "
        "will be considered if it is practical to do so."
    )
    assert mentions[0].kind == "comment"
    assert mentions[0].iso() == "2027-03-01"


def test_be_filed_by():
    mentions = parse_date_mentions(
        "Comments must identify the petition docket number and be filed by April 10, 2027."
    )
    assert mentions[0].kind == "comment"


def test_direct_final_rule_adverse_comments():
    """'effective X, unless significant adverse comments are received by Y':
    X is effective, Y is the comment deadline — same clause."""
    mentions = parse_date_mentions(
        "The direct final rule is effective July 15, 2025, unless significant "
        "adverse comments are received by June 16, 2025."
    )
    kinds = {m.iso(): m.kind for m in mentions}
    assert kinds["2025-07-15"] == "effective"
    assert kinds["2025-06-16"] == "comment"
