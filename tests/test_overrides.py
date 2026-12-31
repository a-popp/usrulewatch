"""Override application and staleness tests."""

from conftest import load_doc

from usrulewatch import db as dbmod
from usrulewatch.ingest import ingest_document
from usrulewatch.overrides import apply_overrides

NOW = "2026-12-26T12:00:00+00:00"


def test_override_applies(conn):
    with conn:
        key = ingest_document(conn, load_doc("2026-26380"), now=NOW)
    overrides = {"document": {key: {"display_comment_deadline": "2027-02-26"}}}
    notes = apply_overrides(conn, overrides, NOW)
    conn.commit()
    row = dbmod.get_document(conn, key)
    assert row["display_comment_deadline"] == "2027-02-26"
    assert any("overridden" in n for n in notes)


def test_override_goes_stale_when_source_changes(conn):
    with conn:
        key = ingest_document(conn, load_doc("2026-26380"), now=NOW)
    overrides = {"document": {key: {"display_comment_deadline": "2027-02-26"}}}
    apply_overrides(conn, overrides, NOW)
    conn.commit()

    # document changes upstream -> override must go stale and re-flag
    doc = load_doc("2026-26380")
    doc["abstract"] = "revised abstract"
    with conn:
        ingest_document(conn, doc, now="2026-12-27T12:00:00+00:00")
    notes = apply_overrides(conn, overrides, "2026-12-27T12:00:00+00:00")
    conn.commit()
    assert any("stale" in n for n in notes)
    flags = conn.execute(
        "SELECT reason FROM review_flags WHERE doc_key=? AND status='open'", (key,)
    ).fetchall()
    assert any(f["reason"] == "override-stale" for f in flags)


def test_unknown_document_ignored(conn):
    notes = apply_overrides(
        conn, {"document": {"2099-00001|2099-01-01": {"display_comment_deadline": "2099-02-01"}}}, NOW
    )
    assert any("unknown document" in n for n in notes)
