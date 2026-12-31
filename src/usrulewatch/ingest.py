"""Ingestion: upsert documents, track revisions, derive relationships and flags.

Design rules (see plan):
- Corrections and withdrawals never silently override deadlines. Conflicts go
  to the review queue; ``overrides.toml`` is the resolution mechanism.
- Upserts are idempotent: unchanged source data produces no new revisions.
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from datetime import datetime, timezone

from . import dates as datemod
from . import db as dbmod

LISTED_TYPES = {"RULE", "PRORULE", "Rule", "Proposed Rule"}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def source_hash(doc: dict) -> str:
    return hashlib.sha256(dbmod.dump_json(doc).encode("utf-8")).hexdigest()


CORRECTION_RE = re.compile(r"\bcorrecting\b|\bcorrections?\b", re.I)


def is_correction(doc: dict) -> bool:
    """Corrections come in two shapes: C1-numbered documents with correction_of
    links, and ordinarily-numbered documents whose action/title says correction
    (word-boundary match — 'Correctional Facilities' is not a correction)."""
    number = doc.get("document_number") or ""
    if (number.startswith("C") and number[1:2].isdigit()) or doc.get("correction_of"):
        return True
    action = doc.get("action") or ""
    title = doc.get("title") or ""
    if CORRECTION_RE.search(action):
        return True
    # titles: match 'Correction' or 'correcting' but not 'Correctional'
    return bool(re.search(r"\bcorrecting\b|\b[Cc]orrections?\b", title))


def is_withdrawal(doc: dict) -> bool:
    """Rule withdrawals always say so in the action field. Title-only matches
    are false positives: airport designations, land withdrawals, applications."""
    return "withdraw" in (doc.get("action") or "").lower()


def _null_if_empty(value):
    return value if value not in ("", []) else None


def ingest_document(conn: sqlite3.Connection, doc: dict, now: str | None = None) -> str:
    """Upsert one document. Returns the doc_key. Caller manages transaction."""
    now = now or utcnow()
    number = doc["document_number"]
    pubdate = doc["publication_date"]
    key = dbmod.doc_key(number, pubdate)
    shash = source_hash(doc)

    correction = is_correction(doc)
    withdrawal = is_withdrawal(doc)
    listed = doc.get("type") in LISTED_TYPES and not correction

    mentions = datemod.parse_date_mentions(doc.get("dates"))
    deadline = datemod.select_comment_deadline(
        mentions, doc.get("comments_close_on"), pubdate
    )
    effective = datemod.select_effective_date(
        mentions, doc.get("effective_on"), doc.get("type")
    )

    existing = dbmod.get_document(conn, key)
    row = {
        "doc_key": key,
        "document_number": number,
        "publication_date": pubdate,
        "type": doc.get("type"),
        "title": _null_if_empty(doc.get("title")),
        "abstract": _null_if_empty(doc.get("abstract")),
        "action": _null_if_empty(doc.get("action")),
        "dates_text": _null_if_empty(doc.get("dates")),
        "api_comments_close_on": doc.get("comments_close_on"),
        "api_effective_on": doc.get("effective_on"),
        "comment_url": doc.get("comment_url"),
        "html_url": doc.get("html_url"),
        "pdf_url": doc.get("pdf_url"),
        "raw_json": dbmod.dump_json(doc),
        "source_hash": shash,
        "is_correction": int(correction),
        "is_listed": int(listed),
        "display_comment_deadline": deadline.display_date.isoformat() if deadline.display_date else None,
        "display_effective_on": effective.display_date.isoformat() if effective.display_date else None,
        "deadline_status": deadline.status,
        "deadline_evidence": deadline.evidence,
        "xml_hash": existing["xml_hash"] if existing else None,
        "last_seen": now,
    }

    changed_notice = None
    if existing:
        cols = set(existing.keys())
        for field in dbmod.TRACKED_FIELDS:
            if field in ("changed_notice", "display_comment_deadline", "display_effective_on",
                         "deadline_status"):
                continue
            old = existing[field] if field in cols else None
            new = row.get(field)
            if (old or None) != (new or None):
                conn.execute(
                    "INSERT INTO revisions(doc_key, changed_at, field, old_value, new_value)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (key, now, field, str(old) if old is not None else None,
                     str(new) if new is not None else None),
                )
        if existing["display_comment_deadline"] != row["display_comment_deadline"]:
            conn.execute(
                "INSERT INTO revisions(doc_key, changed_at, field, old_value, new_value)"
                " VALUES (?, ?, 'display_comment_deadline', ?, ?)",
                (key, now, existing["display_comment_deadline"], row["display_comment_deadline"]),
            )
            changed_notice = (
                f"comment deadline changed {existing['display_comment_deadline']} -> "
                f"{row['display_comment_deadline']}"
            )
        if existing["display_effective_on"] != row["display_effective_on"]:
            conn.execute(
                "INSERT INTO revisions(doc_key, changed_at, field, old_value, new_value)"
                " VALUES (?, ?, 'display_effective_on', ?, ?)",
                (key, now, existing["display_effective_on"], row["display_effective_on"]),
            )
            notice = (
                f"effective date changed {existing['display_effective_on']} -> "
                f"{row['display_effective_on']}"
            )
            changed_notice = f"{changed_notice}; {notice}" if changed_notice else notice
        if changed_notice is None:
            changed_notice = existing["changed_notice"]
    row["changed_notice"] = changed_notice

    if existing:
        conn.execute(
            """UPDATE documents SET type=?, title=?, abstract=?, action=?, dates_text=?,
               api_comments_close_on=?, api_effective_on=?, comment_url=?, html_url=?, pdf_url=?,
               raw_json=?, source_hash=?, is_correction=?, is_listed=?,
               display_comment_deadline=?, display_effective_on=?, deadline_status=?,
               deadline_evidence=?, changed_notice=?, xml_hash=?, last_seen=?
               WHERE doc_key=?""",
            (row["type"], row["title"], row["abstract"], row["action"], row["dates_text"],
             row["api_comments_close_on"], row["api_effective_on"], row["comment_url"],
             row["html_url"], row["pdf_url"], row["raw_json"], row["source_hash"],
             row["is_correction"], row["is_listed"], row["display_comment_deadline"],
             row["display_effective_on"], row["deadline_status"], row["deadline_evidence"],
             row["changed_notice"], row["xml_hash"], row["last_seen"], key),
        )
    else:
        conn.execute(
            """INSERT INTO documents(doc_key, document_number, publication_date, type, title,
               abstract, action, dates_text, api_comments_close_on, api_effective_on, comment_url,
               html_url, pdf_url, raw_json, source_hash, is_correction, is_listed,
               display_comment_deadline, display_effective_on, deadline_status, deadline_evidence,
               changed_notice, xml_hash, first_seen, last_seen)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (key, number, pubdate, row["type"], row["title"], row["abstract"], row["action"],
             row["dates_text"], row["api_comments_close_on"], row["api_effective_on"],
             row["comment_url"], row["html_url"], row["pdf_url"], row["raw_json"], row["source_hash"],
             row["is_correction"], row["is_listed"], row["display_comment_deadline"],
             row["display_effective_on"], row["deadline_status"], row["deadline_evidence"],
             row["changed_notice"], row["xml_hash"], now, now),
        )

    conn.execute("DELETE FROM document_agencies WHERE doc_key=?", (key,))
    for agency in doc.get("agencies") or []:
        conn.execute(
            "INSERT OR IGNORE INTO agencies(id, name, raw_name, slug, parent_id) VALUES (?,?,?,?,?)",
            (agency.get("id"), agency.get("name"), agency.get("raw_name"),
             agency.get("slug"), agency.get("parent_id")),
        )
        if agency.get("id") is not None:
            conn.execute(
                "INSERT OR IGNORE INTO document_agencies(doc_key, agency_id) VALUES (?,?)",
                (key, agency["id"]),
            )

        conn.execute("DELETE FROM document_dockets WHERE doc_key=?", (key,))
    for docket in doc.get("dockets") or []:
        did = docket.get("id")
        if did:
            conn.execute(
                "INSERT OR IGNORE INTO document_dockets(doc_key, docket_id, raw_json) VALUES (?,?,?)",
                (key, did, dbmod.dump_json(docket)),
            )

    conn.execute("DELETE FROM document_cfr WHERE doc_key=?", (key,))
    for cfr in doc.get("cfr_references") or []:
        conn.execute(
            "INSERT OR IGNORE INTO document_cfr(doc_key, title, part, chapter) VALUES (?,?,?,?)",
            (key, cfr.get("title"), str(cfr.get("part") or ""), cfr.get("chapter")),
        )

    conn.execute("DELETE FROM date_mentions WHERE doc_key=? AND source='dates_text'", (key,))
    for mention in mentions:
        conn.execute(
            "INSERT OR IGNORE INTO date_mentions(doc_key, date, kind, sentence, source)"
            " VALUES (?,?,?,?, 'dates_text')",
            (key, mention.iso(), mention.kind, mention.sentence),
        )

    _ingest_relationships(conn, doc, key, pubdate)
    _resolve_phantom_keys(conn, number, key)
    _apply_review_flags(conn, doc, key, deadline, withdrawal, correction, now)
    return key


def _resolve_phantom_keys(conn, number: str, real_key: str) -> None:
    """Replace placeholder 'number|?' keys once the real document is ingested."""
    phantom = f"{number}|?"
    for column in ("earlier_doc_key", "later_doc_key"):
        rows = conn.execute(
            f"SELECT rowid, * FROM relationships WHERE {column}=?", (phantom,)
        ).fetchall()
        for row in rows:
            # drop the row if resolving it would duplicate an existing one
            earlier = real_key if column == "earlier_doc_key" else row["earlier_doc_key"]
            later = real_key if column == "later_doc_key" else row["later_doc_key"]
            dupe = conn.execute(
                "SELECT 1 FROM relationships WHERE earlier_doc_key=? AND later_doc_key=?"
                " AND kind=? AND observed_by=?",
                (earlier, later, row["kind"], row["observed_by"]),
            ).fetchone()
            conn.execute("DELETE FROM relationships WHERE rowid=?", (row["rowid"],))
            if dupe is None:
                conn.execute(
                    "INSERT INTO relationships(earlier_doc_key, later_doc_key, kind, evidence,"
                    " detected_via, observed_by) VALUES (?,?,?,?,?,?)",
                    (earlier, later, row["kind"], row["evidence"], row["detected_via"],
                     row["observed_by"]),
                )


def _find_key_for_number(conn, number):
    row = conn.execute(
        "SELECT doc_key FROM documents WHERE document_number=? ORDER BY publication_date DESC LIMIT 1",
        (number,),
    ).fetchone()
    return row["doc_key"] if row else None


def _ingest_relationships(conn, doc, key, pubdate):
    number = doc["document_number"]
    for targets, self_is_later in (
        ([doc.get("correction_of")], True),
        (doc.get("corrections") or [], False),
    ):
        for url in targets:
            if not url:
                continue
            other_number = url.rstrip("/").rsplit("/", 1)[-1].replace(".json", "")
            other_key = _find_key_for_number(conn, other_number) or f"{other_number}|?"
            earlier, later = (other_key, key) if self_is_later else (key, other_key)
            conn.execute(
                "INSERT OR IGNORE INTO relationships(earlier_doc_key, later_doc_key, kind,"
                " evidence, detected_via, observed_by) VALUES (?,?,?,?,?,?)",
                (earlier, later, "correction", url, "correction_of", key),
            )

    conn.execute(
        "DELETE FROM relationships WHERE detected_via='related_documents' AND observed_by=?",
        (key,),
    )
    for group, entries in (doc.get("related_documents") or {}).items():
        for entry in entries:
            other_number = entry.get("document_number")
            if not other_number or other_number == number:
                continue
            other_key = _find_key_for_number(conn, other_number) or f"{other_number}|?"
            other_pub = entry.get("publication_date")
            rel_type = entry.get("relationship_type") or "related"
            if other_pub and other_pub < pubdate:
                earlier, later = other_key, key
            else:
                earlier, later = key, other_key
            evidence = f"{group}: {(entry.get('action') or entry.get('title') or '')[:200]}"
            conn.execute(
                "INSERT OR IGNORE INTO relationships(earlier_doc_key, later_doc_key, kind,"
                " evidence, detected_via, observed_by) VALUES (?,?,?,?,?,?)",
                (earlier, later, rel_type, evidence, "related_documents", key),
            )


MACHINE_REASONS = {
    "deadline-conflict", "wrong-year-suspected", "withdrawal", "correction", "missing-dates",
    "unverified-api-deadline",
}


def _apply_review_flags(conn, doc, key, deadline, withdrawal, correction, now):
    """Recompute machine flags: add applicable ones, auto-resolve cleared ones.

    Human-resolved flags stay resolved; 'override-stale' is managed by the
    overrides module and never auto-resolves here.
    """
    applicable: list[tuple[str, str | None]] = []
    if deadline.flag_reason:
        applicable.append((deadline.flag_reason, deadline.evidence))
    if withdrawal:
        applicable.append(
            ("withdrawal", f"action={doc.get('action')!r} title={doc.get('title')!r}")
        )
    if correction:
        applicable.append(
            ("correction",
             f"correction_of={doc.get('correction_of')} corrections={doc.get('corrections')}")
        )
    if doc.get("type") in LISTED_TYPES and not correction and not doc.get("dates"):
        applicable.append(("missing-dates", "no dates text in API response"))

    for reason, evidence in applicable:
        dbmod.add_review_flag(conn, key, reason, evidence, now)
    active = {reason for reason, _ in applicable}
    stale = [
        row["reason"]
        for row in conn.execute(
            "SELECT DISTINCT reason FROM review_flags WHERE doc_key=? AND status='open'", (key,)
        ).fetchall()
        if row["reason"] in MACHINE_REASONS and row["reason"] not in active
    ]
    dbmod.resolve_review_flags(conn, key, stale)


def store_document_text(conn, key, xml_bytes, now=None):
    """Cache extracted preamble sections by content hash. Returns True if new/changed."""
    from .fulltext import PARSER_VERSION, parse_preamble

    now = now or utcnow()
    xhash = hashlib.sha256(xml_bytes).hexdigest()
    existing = conn.execute(
        "SELECT xml_hash, parser_version FROM document_text WHERE doc_key=?", (key,)
    ).fetchone()
    if (
        existing
        and existing["xml_hash"] == xhash
        and existing["parser_version"] >= PARSER_VERSION
    ):
        return False
    sections = parse_preamble(xml_bytes)
    conn.execute(
        "INSERT INTO document_text(doc_key, xml_hash, summary, dates, addresses,"
        " supplementary, parser_version, fetched_at) VALUES (?,?,?,?,?,?,?,?)"
        " ON CONFLICT(doc_key) DO UPDATE SET xml_hash=excluded.xml_hash,"
        " summary=excluded.summary, dates=excluded.dates, addresses=excluded.addresses,"
        " supplementary=excluded.supplementary, parser_version=excluded.parser_version,"
        " fetched_at=excluded.fetched_at",
        (key, xhash, sections.summary, sections.dates, sections.addresses,
         sections.supplementary, PARSER_VERSION, now),
    )
    conn.execute("UPDATE documents SET xml_hash=? WHERE doc_key=?", (xhash, key))
    return True
