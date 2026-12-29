"""Backfill and update orchestration.

- Backfill: weekly publication-date windows over the last N days, plus any
  older document still open for comment.
- Update: recent publications with a 7-day overlap, plus a recheck of every
  listed document whose comment deadline is still in the future.
- Every run is recorded in the ``runs`` table; failures leave the row in
  ``failed`` status so the run can be safely repeated.
"""

from __future__ import annotations

import sqlite3
import sys
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import db as dbmod
from .fr_api import Client, open_for_comment_since, publication_window, type_conditions
from .ingest import ingest_document, source_hash, store_document_text, utcnow
from .overrides import apply_overrides, load_overrides

EASTERN = ZoneInfo("America/New_York")

WINDOW_DAYS = 7
UPDATE_OVERLAP_DAYS = 7


def today_et() -> date:
    """Federal Register deadlines are America/New_York calendar dates."""
    return datetime.now(EASTERN).date()


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def start_run(conn: sqlite3.Connection, command: str) -> int:
    cur = conn.execute(
        "INSERT INTO runs(command, started_at, status) VALUES (?,?, 'running')",
        (command, utcnow()),
    )
    conn.commit()
    return int(cur.lastrowid)


def finish_run(conn: sqlite3.Connection, run_id: int, status: str, notes: str) -> None:
    conn.execute(
        "UPDATE runs SET finished_at=?, status=?, notes=? WHERE id=?",
        (utcnow(), status, notes, run_id),
    )
    conn.commit()


def ingest_one(
    conn: sqlite3.Connection,
    client: Client,
    doc: dict,
    fetch_xml: bool = True,
    xml_delay: float = 0.0,
) -> str:
    """Ingest a document and its full text in a single transaction."""
    existing = dbmod.get_document(conn, dbmod.doc_key(doc["document_number"], doc["publication_date"]))
    unchanged = existing is not None and existing["source_hash"] == source_hash(doc)
    has_text = bool(existing) and conn.execute(
        "SELECT 1 FROM document_text WHERE doc_key=?", (existing["doc_key"],)
    ).fetchone() is not None
    with conn:
        key = ingest_document(conn, doc)
    # Skip the XML download when metadata is unchanged and text is cached:
    # re-running ingestion must not repeat work. XML rarely changes without
    # the document metadata changing, and open documents are re-fetched in
    # full during updates.
    if fetch_xml and doc.get("full_text_xml_url") and not (unchanged and has_text):
        if xml_delay:
            time.sleep(xml_delay)
        try:
            xml_bytes = client.get_xml(doc["full_text_xml_url"])
        except Exception as exc:  # noqa: BLE001 - record and continue; XML is supplementary
            log(f"  xml fetch failed for {doc['document_number']}: {exc}")
        else:
            with conn:
                store_document_text(conn, key, xml_bytes)
    return key


def ingest_related(conn: sqlite3.Connection, client: Client, doc: dict) -> int:
    """Fetch and ingest related documents (any type) as related records."""
    count = 0
    seen: set[str] = set()
    for entries in (doc.get("related_documents") or {}).values():
        for entry in entries:
            number = entry.get("document_number")
            if not number or number in seen:
                continue
            seen.add(number)
            existing = conn.execute(
                "SELECT doc_key FROM documents WHERE document_number=?", (number,)
            ).fetchone()
            if existing:
                continue
            try:
                related = client.get_document(number)
            except Exception as exc:  # noqa: BLE001
                log(f"  related fetch failed for {number}: {exc}")
                continue
            if related.get("publication_date"):
                ingest_one(conn, client, related, fetch_xml=False)
                count += 1
    return count


def backfill(
    conn: sqlite3.Connection,
    client: Client,
    days: int = 90,
    overrides_path: str = "overrides.toml",
    include_related: bool = True,
) -> dict[str, int]:
    run_id = start_run(conn, f"backfill --days {days}")
    stats = {"documents": 0, "related": 0, "errors": 0}
    today = today_et()
    start = today - timedelta(days=days)
    try:
        window_end = today
        while window_end > start:
            window_start = max(start, window_end - timedelta(days=WINDOW_DAYS - 1))
            conditions = type_conditions() | publication_window(
                window_start.isoformat(), window_end.isoformat()
            )
            log(f"window {window_start} .. {window_end}")
            for doc in client.search(conditions):
                try:
                    ingest_one(conn, client, doc)
                    stats["documents"] += 1
                    if include_related:
                        stats["related"] += ingest_related(conn, client, doc)
                except Exception as exc:  # noqa: BLE001
                    stats["errors"] += 1
                    log(f"  ingest failed for {doc.get('document_number')}: {exc}")
            window_end = window_start - timedelta(days=1)

        # Older documents still open for comment.
        log("fetching older documents still open for comment")
        conditions = type_conditions() | open_for_comment_since(today.isoformat()) | {
            "conditions[publication_date][lte]": (start - timedelta(days=1)).isoformat()
        }
        for doc in client.search(conditions):
            try:
                ingest_one(conn, client, doc)
                stats["documents"] += 1
                if include_related:
                    stats["related"] += ingest_related(conn, client, doc)
            except Exception as exc:  # noqa: BLE001
                stats["errors"] += 1
                log(f"  ingest failed for {doc.get('document_number')}: {exc}")

        notes = apply_overrides(conn, load_overrides(overrides_path), utcnow())
        conn.commit()
        for note in notes:
            log(f"override: {note}")
        status = "ok" if stats["errors"] == 0 else "completed-with-errors"
        finish_run(conn, run_id, status, dbmod.dump_json(stats))
    except Exception as exc:
        conn.commit()
        finish_run(conn, run_id, "failed", f"{type(exc).__name__}: {exc}")
        raise
    return stats


def reprocess(conn: sqlite3.Connection) -> dict[str, int]:
    """Recompute all derived data from stored raw_json, offline.

    Logic upgrades (date classification, correction detection, flag rules)
    take effect without new API calls. Because the source data is unchanged,
    a correct implementation produces no new revisions.
    """
    import json as jsonlib

    run_id = start_run(conn, "reprocess")
    rows = conn.execute("SELECT doc_key, raw_json FROM documents").fetchall()
    stats = {"documents": 0, "errors": 0}
    try:
        for row in rows:
            try:
                with conn:
                    ingest_document(conn, jsonlib.loads(row["raw_json"]))
                stats["documents"] += 1
            except Exception as exc:  # noqa: BLE001
                stats["errors"] += 1
                log(f"  reprocess failed for {row['doc_key']}: {exc}")
        notes = apply_overrides(conn, load_overrides("overrides.toml"), utcnow())
        conn.commit()
        for note in notes:
            log(f"override: {note}")
        status = "ok" if stats["errors"] == 0 else "completed-with-errors"
        finish_run(conn, run_id, status, dbmod.dump_json(stats))
    except Exception as exc:
        conn.commit()
        finish_run(conn, run_id, "failed", f"{type(exc).__name__}: {exc}")
        raise
    return stats


def update(
    conn: sqlite3.Connection,
    client: Client,
    overrides_path: str = "overrides.toml",
    include_related: bool = True,
) -> dict[str, int]:
    run_id = start_run(conn, "update")
    stats = {"documents": 0, "rechecked": 0, "related": 0, "errors": 0}
    today = today_et()
    start = today - timedelta(days=UPDATE_OVERLAP_DAYS)
    try:
        conditions = type_conditions() | publication_window(start.isoformat(), today.isoformat())
        log(f"recent window {start} .. {today}")
        for doc in client.search(conditions):
            try:
                ingest_one(conn, client, doc)
                stats["documents"] += 1
                if include_related:
                    stats["related"] += ingest_related(conn, client, doc)
            except Exception as exc:  # noqa: BLE001
                stats["errors"] += 1
                log(f"  ingest failed for {doc.get('document_number')}: {exc}")

        # Recheck listed documents with open or unresolved comment deadlines.
        rows = conn.execute(
            "SELECT document_number FROM documents WHERE is_listed=1 AND is_correction=0"
            " AND (display_comment_deadline >= ? OR deadline_status IN ('unresolved', 'conflict'))",
            (today.isoformat(),),
        ).fetchall()
        log(f"rechecking {len(rows)} open/unresolved documents")
        for row in rows:
            try:
                fresh = client.get_document(row["document_number"])
                ingest_one(conn, client, fresh, fetch_xml=True)
                stats["rechecked"] += 1
            except Exception as exc:  # noqa: BLE001
                stats["errors"] += 1
                log(f"  recheck failed for {row['document_number']}: {exc}")

        notes = apply_overrides(conn, load_overrides(overrides_path), utcnow())
        conn.commit()
        for note in notes:
            log(f"override: {note}")
        status = "ok" if stats["errors"] == 0 else "completed-with-errors"
        finish_run(conn, run_id, status, dbmod.dump_json(stats))
    except Exception as exc:
        conn.commit()
        finish_run(conn, run_id, "failed", f"{type(exc).__name__}: {exc}")
        raise
    return stats
