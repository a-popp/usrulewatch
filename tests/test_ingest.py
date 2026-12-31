"""Ingestion tests: idempotency, revisions, relationships, review flags."""


from usrulewatch import db as dbmod
from usrulewatch.ingest import ingest_document, store_document_text

from conftest import load_doc, load_xml

NOW = "2026-12-26T12:00:00+00:00"


def ingest(conn, number, now=NOW):
    with conn:
        return ingest_document(conn, load_doc(number), now=now)


def test_basic_ingest(conn):
    key = ingest(conn, "2026-26227")
    row = dbmod.get_document(conn, key)
    assert row is not None
    assert row["document_number"] == "2026-26227"
    assert row["is_listed"] == 1
    assert row["display_comment_deadline"] == "2027-01-22"
    assert row["deadline_status"] == "confirmed"
    # dimension rows
    assert conn.execute(
        "SELECT COUNT(*) n FROM document_agencies WHERE doc_key=?", (key,)
    ).fetchone()["n"] >= 1
    assert conn.execute(
        "SELECT COUNT(*) n FROM date_mentions WHERE doc_key=?", (key,)
    ).fetchone()["n"] >= 1


def test_idempotent_reingest(conn):
    ingest(conn, "2026-26227")
    counts_before = dbmod.counts(conn)
    ingest(conn, "2026-26227", now="2026-12-27T12:00:00+00:00")
    counts_after = dbmod.counts(conn)
    assert counts_before["documents"] == counts_after["documents"]
    assert counts_before["revisions"] == counts_after["revisions"]
    assert counts_before["review_flags"] == counts_after["review_flags"]
    assert counts_before["date_mentions"] == counts_after["date_mentions"]


def test_revision_tracked_on_change(conn):
    key = ingest(conn, "2026-26227")
    doc = load_doc("2026-26227")
    doc["comments_close_on"] = "2027-02-01"
    doc["dates"] = "Comments must be received on or before February 1, 2027."
    with conn:
        ingest_document(conn, doc, now="2026-12-27T12:00:00+00:00")
    revs = conn.execute(
        "SELECT field, old_value, new_value FROM revisions WHERE doc_key=?", (key,)
    ).fetchall()
    fields = {r["field"] for r in revs}
    assert "display_comment_deadline" in fields
    row = dbmod.get_document(conn, key)
    assert row["display_comment_deadline"] == "2027-02-01"
    assert row["changed_notice"] is not None


def test_conflict_flag_for_reply_deadline(conn):
    key = ingest(conn, "2026-26380")
    row = dbmod.get_document(conn, key)
    # earliest general comment date wins over the API's reply-comment date
    assert row["display_comment_deadline"] == "2027-02-26"
    assert row["deadline_status"] == "conflict"
    flags = conn.execute(
        "SELECT reason FROM review_flags WHERE doc_key=? AND status='open'", (key,)
    ).fetchall()
    assert any(f["reason"] == "deadline-conflict" for f in flags)


def test_wrong_year_flag(conn):
    key = ingest(conn, "2026-25869")
    flags = conn.execute(
        "SELECT reason FROM review_flags WHERE doc_key=? AND status='open'", (key,)
    ).fetchall()
    assert any(f["reason"] == "wrong-year-suspected" for f in flags)


def test_withdrawal_flagged(conn):
    key = ingest(conn, "2026-24698")
    flags = conn.execute(
        "SELECT reason FROM review_flags WHERE doc_key=? AND status='open'", (key,)
    ).fetchall()
    assert any(f["reason"] == "withdrawal" for f in flags)


def test_correction_not_listed(conn):
    key = ingest(conn, "C1-2026-17108")
    row = dbmod.get_document(conn, key)
    assert row["is_correction"] == 1
    assert row["is_listed"] == 0
    flags = conn.execute(
        "SELECT reason FROM review_flags WHERE doc_key=?", (key,)
    ).fetchall()
    assert any(f["reason"] == "correction" for f in flags)


def test_correction_relationship(conn):
    ingest(conn, "2026-17108")
    ingest(conn, "C1-2026-17108")
    rows = conn.execute(
        "SELECT * FROM relationships WHERE kind='correction'"
    ).fetchall()
    assert len(rows) >= 1
    row = rows[0]
    assert row["earlier_doc_key"].startswith("2026-17108|")
    assert row["later_doc_key"].startswith("C1-2026-17108|")


def test_related_documents_relationships(conn):
    ingest(conn, "2026-25869")
    rows = conn.execute(
        "SELECT kind, earlier_doc_key, later_doc_key FROM relationships"
        " WHERE detected_via='related_documents'"
    ).fetchall()
    assert len(rows) >= 3
    # the NPRM (2026-13805, published earlier) must sort before this document
    nprm = [r for r in rows if "2026-13805" in r["earlier_doc_key"]]
    assert nprm, "expected relationship with NPRM as earlier document"
    # extension type preserved when the API supplies it
    kinds = {r["kind"] for r in rows}
    assert "extension_of_comment_period" in kinds or "related" in kinds


def test_xml_storage_and_reparse(conn):
    key = ingest(conn, "2026-26380")
    with conn:
        changed = store_document_text(conn, key, load_xml("2026-26380"))
    assert changed is True
    with conn:
        changed_again = store_document_text(conn, key, load_xml("2026-26380"))
    assert changed_again is False
    row = conn.execute(
        "SELECT summary, dates, supplementary FROM document_text WHERE doc_key=?", (key,)
    ).fetchone()
    assert row["summary"]
    assert row["dates"]
    assert "February 26, 2027" in row["dates"]


def test_run_recovers_after_failure(conn):
    """A failed upsert mid-transaction must not leave partial dimension rows."""
    doc = load_doc("2026-26227")
    key = dbmod.doc_key(doc["document_number"], doc["publication_date"])
    try:
        with conn:
            ingest_document(conn, doc, now=NOW)
            raise RuntimeError("simulated crash after upsert")
    except RuntimeError:
        pass
    # transaction rolled back entirely
    assert dbmod.get_document(conn, key) is None
    assert conn.execute(
        "SELECT COUNT(*) n FROM document_agencies WHERE doc_key=?", (key,)
    ).fetchone()["n"] == 0
    # and a retry succeeds cleanly
    ingest(conn, "2026-26227")
    assert dbmod.get_document(conn, key) is not None


def test_unlinked_correction_detected_by_action(conn):
    """2026-26178: 'correction' in action but no correction_of and no C1- number."""
    key = ingest(conn, "2026-26178")
    row = dbmod.get_document(conn, key)
    assert row["is_correction"] == 1
    assert row["is_listed"] == 0


def test_correctional_facilities_not_a_correction(conn):
    """'Correctional Facilities' in a title must not trigger correction detection."""
    key = ingest(conn, "2026-26380")
    row = dbmod.get_document(conn, key)
    assert row["is_correction"] == 0
    assert row["is_listed"] == 1


def test_phantom_keys_resolve_when_original_arrives(conn):
    """Ingesting the correction before the original must still produce a
    correction relationship pointing at the real document key."""
    ingest(conn, "C1-2026-17108")
    # phantom key exists before the original arrives
    phantoms = conn.execute(
        "SELECT COUNT(*) n FROM relationships WHERE earlier_doc_key LIKE '%|?'"
    ).fetchone()["n"]
    assert phantoms >= 1
    ingest(conn, "2026-17108")
    phantoms_after = conn.execute(
        "SELECT COUNT(*) n FROM relationships WHERE earlier_doc_key LIKE '%|?'"
        " AND earlier_doc_key LIKE '2026-17108%'"
    ).fetchone()["n"]
    assert phantoms_after == 0
    rows = conn.execute(
        "SELECT * FROM relationships WHERE kind='correction'"
    ).fetchall()
    assert any(
        r["earlier_doc_key"].startswith("2026-17108|2")
        and r["later_doc_key"].startswith("C1-2026-17108|")
        for r in rows
    )


def test_airport_designation_withdrawal_not_flagged(conn):
    """'Withdrawal of International Airport Designation' is a proposed rule
    withdrawing a designation, not a rule withdrawal — no withdrawal flag."""
    key = ingest(conn, "2026-17108")
    flags = conn.execute(
        "SELECT reason FROM review_flags WHERE doc_key=?", (key,)
    ).fetchall()
    assert not any(f["reason"] == "withdrawal" for f in flags)


def test_flags_autoresolve_when_condition_clears(conn):
    """If upstream fixes wrong-year data, the flag closes itself on re-ingest."""
    key = ingest(conn, "2026-25869")
    assert conn.execute(
        "SELECT COUNT(*) n FROM review_flags WHERE doc_key=? AND reason='wrong-year-suspected'"
        " AND status='open'", (key,)
    ).fetchone()["n"] == 1
    doc = load_doc("2026-25869")
    doc["dates"] = "The closing date for filing comments is January 4, 2027."
    doc["comments_close_on"] = "2027-01-04"
    with conn:
        ingest_document(conn, doc, now="2026-12-27T12:00:00+00:00")
    open_flags = conn.execute(
        "SELECT COUNT(*) n FROM review_flags WHERE doc_key=? AND reason='wrong-year-suspected'"
        " AND status='open'", (key,)
    ).fetchone()["n"]
    assert open_flags == 0
    resolved = conn.execute(
        "SELECT COUNT(*) n FROM review_flags WHERE doc_key=? AND status='resolved'", (key,)
    ).fetchone()["n"]
    assert resolved >= 1


def test_preamble_sections_outside_preamb():
    """2026-26055 places SUPLINF as a sibling of PREAMB, not a child.
    Parser v1 only looked inside PREAMB and silently dropped all
    supplementary information."""
    from usrulewatch.fulltext import parse_preamble

    sections = parse_preamble(load_xml("2026-26055"))
    assert sections.supplementary
    assert len(sections.supplementary) > 10000
    assert sections.dates
    assert "January 21, 2027" in sections.dates


def test_parser_version_triggers_reparse(conn):
    """A stale parser_version must re-parse even when the XML hash matches."""
    key = ingest(conn, "2026-26380")
    xml = load_xml("2026-26380")
    with conn:
        assert store_document_text(conn, key, xml) is True
    conn.execute("UPDATE document_text SET parser_version=0 WHERE doc_key=?", (key,))
    conn.commit()
    with conn:
        assert store_document_text(conn, key, xml) is True
    with conn:
        assert store_document_text(conn, key, xml) is False
