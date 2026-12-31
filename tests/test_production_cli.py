"""Production selection and CLI smoke tests. Offline throughout."""

import copy
import json

from conftest import load_doc, load_xml

from usrulewatch.ingest import ingest_document, store_document_text
from usrulewatch.production import select_eval_documents

NOW = "2026-12-26T12:00:00+00:00"


def make_doc(number: str, pubdate: str, title: str) -> dict:
    doc = copy.deepcopy(load_doc("2026-26227"))
    doc["document_number"] = number
    doc["publication_date"] = pubdate
    doc["title"] = title
    return doc


def add_listed_doc(conn, number, pubdate, title, abstract="A test abstract."):
    doc = make_doc(number, pubdate, title)
    doc["abstract"] = abstract
    with conn:
        key = ingest_document(conn, doc, now=NOW)
    with conn:
        store_document_text(conn, key, load_xml("2026-26227"))
    return key


def test_selection_respects_n_and_excludes_summarized(conn):
    keys = [
        add_listed_doc(conn, f"2026-3000{i}", f"2026-12-{10 + i:02d}", f"Doc {i}")
        for i in range(5)
    ]
    picked = select_eval_documents(conn, 3)
    assert len(picked) == 3
    # mark one as summarized-pass for the current prompt version
    conn.execute(
        "INSERT INTO summaries(doc_key, model, prompt_version, source_hash, created_at,"
        " validation) VALUES (?,?,?,?,?,'pass')",
        (keys[0], "glm-5.3-flash", "v7", "x", NOW),
    )
    conn.commit()
    picked2 = select_eval_documents(conn, 5)
    assert keys[0] not in {d["doc_key"] for d in picked2}
    assert len(picked2) == 4  # only the unsummarized remain eligible


def test_selection_prioritizes_text_only_deadline_shape(conn):
    plain = add_listed_doc(conn, "2026-31000", "2026-12-10", "Plain doc")
    special = add_listed_doc(conn, "2026-31001", "2026-12-11", "Objection doc")
    conn.execute(
        "UPDATE documents SET deadline_status='text-only' WHERE doc_key=?", (special,)
    )
    conn.execute(
        "UPDATE documents SET deadline_status='confirmed' WHERE doc_key=?", (plain,)
    )
    conn.commit()
    picked = select_eval_documents(conn, 1)
    assert picked[0]["doc_key"] == special


def test_cli_report_smoke(tmp_path, capsys):
    from usrulewatch.cli import main

    rc = main(["--db", str(tmp_path / "t.sqlite"), "report"])
    assert rc == 0
    out = capsys.readouterr().out
    assert out  # report prints something even on an empty database


def test_cli_review_list_smoke(tmp_path):
    from usrulewatch.cli import main

    rc = main(["--db", str(tmp_path / "t.sqlite"), "review", "list"])
    assert rc == 0


def test_cli_parser_rejects_unknown_command():
    import pytest

    from usrulewatch.cli import build_parser

    with pytest.raises(SystemExit):
        build_parser().parse_args(["nonexistent-command"])


def test_input_assembly_merges_divergent_date_sources():
    """Neither API dates_text nor the XML dates section is complete alone."""
    from usrulewatch.summarize import build_prompt_input

    doc = {
        "abstract": "x",
        "dates_text": "This rule is effective March 1, 2027.",
        "type": "Rule",
        "action": "a",
        "title": "t",
        "publication_date": "2026-12-01",
    }
    sections = {
        "dates": "This rule is effective March 1, 2027. Comments must be received "
        "by February 22, 2027.",
    }
    pi = build_prompt_input(doc, sections)
    assert "February 22, 2027" in pi.body
    # identical sources are not duplicated
    sections_same = {"dates": "This rule is effective March 1, 2027."}
    pi2 = build_prompt_input(doc, sections_same)
    assert pi2.body.count("effective March 1, 2027") == 1


def test_comma_less_and_ordinal_dates_accepted():
    from usrulewatch.summarize import validate_summary

    source = "Comments must be received on or before October 20, 2026. The rule affects 100 entities."
    for variant in ("October 20, 2026", "October 20 2026", "October 20th, 2026", "October 20th 2026"):
        parsed = {
            "headline": "Test headline",
            "summary": f"You can send comments until {variant}. "
            "This affects 100 entities in total across the country and abroad.",
            "topics": ["environment"],
            "evidence": ["Comments must be received on or before October 20, 2026."],
        }
        assert validate_summary(parsed, source) == [], variant


def test_store_summary_roundtrip_json(conn):
    """Topics/evidence survive the json round trip used in revalidation."""
    key = add_listed_doc(conn, "2026-31002", "2026-12-12", "Roundtrip doc")
    conn.execute(
        "INSERT INTO summaries(doc_key, model, prompt_version, source_hash, created_at,"
        " headline, summary, topics, evidence, validation)"
        " VALUES (?,?,?,?,?,?,?,?,?, 'pass')",
        (key, "glm-5.3-flash", "v7", "x", NOW, "h", "s" * 120,
         json.dumps(["environment"]), json.dumps(["quote one"])),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM summaries WHERE doc_key=?", (key,)).fetchone()
    assert json.loads(row["topics"]) == ["environment"]
    assert json.loads(row["evidence"]) == ["quote one"]
