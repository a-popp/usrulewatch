"""SQLite schema and helpers.

Every table keys documents by ``doc_key`` = ``document_number|publication_date``.
Upserts are idempotent: re-running ingestion over unchanged data is a no-op.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA_VERSION = 4

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    doc_key TEXT PRIMARY KEY,
    document_number TEXT NOT NULL,
    publication_date TEXT NOT NULL,
    type TEXT,
    title TEXT,
    abstract TEXT,
    action TEXT,
    dates_text TEXT,
    api_comments_close_on TEXT,
    api_effective_on TEXT,
    comment_url TEXT,
    html_url TEXT,
    pdf_url TEXT,
    raw_json TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    is_correction INTEGER NOT NULL DEFAULT 0,
    is_listed INTEGER NOT NULL DEFAULT 1,
    display_comment_deadline TEXT,
    display_effective_on TEXT,
    deadline_status TEXT,
    deadline_evidence TEXT,
    changed_notice TEXT,
    xml_hash TEXT,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    UNIQUE (document_number, publication_date)
);
CREATE INDEX IF NOT EXISTS idx_documents_deadline ON documents(display_comment_deadline);
CREATE INDEX IF NOT EXISTS idx_documents_pubdate ON documents(publication_date);

CREATE TABLE IF NOT EXISTS agencies (
    id INTEGER PRIMARY KEY,
    name TEXT,
    raw_name TEXT,
    slug TEXT,
    parent_id INTEGER
);

CREATE TABLE IF NOT EXISTS document_agencies (
    doc_key TEXT NOT NULL,
    agency_id INTEGER NOT NULL,
    PRIMARY KEY (doc_key, agency_id)
);

CREATE TABLE IF NOT EXISTS document_dockets (
    doc_key TEXT NOT NULL,
    docket_id TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    PRIMARY KEY (doc_key, docket_id)
);

CREATE TABLE IF NOT EXISTS document_cfr (
    doc_key TEXT NOT NULL,
    title INTEGER,
    part TEXT,
    chapter TEXT,
    PRIMARY KEY (doc_key, title, part)
);

CREATE TABLE IF NOT EXISTS document_text (
    doc_key TEXT PRIMARY KEY,
    xml_hash TEXT NOT NULL,
    summary TEXT,
    dates TEXT,
    addresses TEXT,
    supplementary TEXT,
    parser_version INTEGER NOT NULL DEFAULT 1,
    fetched_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS date_mentions (
    doc_key TEXT NOT NULL,
    date TEXT NOT NULL,
    kind TEXT NOT NULL,
    sentence TEXT NOT NULL,
    source TEXT NOT NULL,
    PRIMARY KEY (doc_key, date, kind, sentence)
);

CREATE TABLE IF NOT EXISTS relationships (
    earlier_doc_key TEXT NOT NULL,
    later_doc_key TEXT NOT NULL,
    kind TEXT NOT NULL,
    evidence TEXT,
    detected_via TEXT NOT NULL,
    observed_by TEXT NOT NULL,
    PRIMARY KEY (earlier_doc_key, later_doc_key, kind, observed_by)
);

CREATE TABLE IF NOT EXISTS revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_key TEXT NOT NULL,
    changed_at TEXT NOT NULL,
    field TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT
);
CREATE INDEX IF NOT EXISTS idx_revisions_doc ON revisions(doc_key);

CREATE TABLE IF NOT EXISTS review_flags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_key TEXT NOT NULL,
    created_at TEXT NOT NULL,
    reason TEXT NOT NULL,
    evidence TEXT,
    status TEXT NOT NULL DEFAULT 'open'
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_review_open
    ON review_flags(doc_key, reason) WHERE status = 'open';

CREATE TABLE IF NOT EXISTS override_applications (
    doc_key TEXT NOT NULL,
    field TEXT NOT NULL,
    value TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    applied_at TEXT NOT NULL,
    PRIMARY KEY (doc_key, field)
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    command TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL DEFAULT 'running',
    notes TEXT
);

CREATE TABLE IF NOT EXISTS summaries (
    doc_key TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    headline TEXT,
    summary TEXT,
    topics TEXT,
    evidence TEXT,
    input_tokens INTEGER,
    output_tokens INTEGER,
    cost_usd REAL,
    truncated_input INTEGER NOT NULL DEFAULT 0,
    validation TEXT NOT NULL,
    validation_detail TEXT,
    PRIMARY KEY (doc_key, model, prompt_version)
);

CREATE TABLE IF NOT EXISTS budget_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    month TEXT NOT NULL,
    model TEXT NOT NULL,
    doc_key TEXT,
    purpose TEXT NOT NULL,
    reserved_usd REAL NOT NULL,
    actual_usd REAL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    status TEXT NOT NULL DEFAULT 'reserved'
);
CREATE INDEX IF NOT EXISTS idx_budget_month ON budget_entries(month);
"""

TRACKED_FIELDS = [
    "type", "title", "abstract", "action", "dates_text", "api_comments_close_on",
    "api_effective_on", "comment_url", "display_comment_deadline",
    "display_effective_on", "deadline_status", "changed_notice",
]


def connect(path: str | Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO meta(key, value) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),)
        )
        conn.commit()
    elif int(row["value"]) < SCHEMA_VERSION:
        # v3 added summaries/budget_entries (created by the executescript
        # above); v4 adds document_text.parser_version.
        if int(row["value"]) < 4:
            try:
                conn.execute(
                    "ALTER TABLE document_text ADD COLUMN"
                    " parser_version INTEGER NOT NULL DEFAULT 1"
                )
            except sqlite3.OperationalError:
                pass  # fresh databases already have the column
        conn.execute(
            "UPDATE meta SET value=? WHERE key='schema_version'", (str(SCHEMA_VERSION),)
        )
        conn.commit()
    elif int(row["value"]) != SCHEMA_VERSION:
        raise RuntimeError(
            f"database schema version {row['value']} != expected {SCHEMA_VERSION}; migrate first"
        )
    return conn


def doc_key(document_number: str, publication_date: str) -> str:
    return f"{document_number}|{publication_date}"


def add_review_flag(
    conn: sqlite3.Connection,
    key: str,
    reason: str,
    evidence: str | None,
    now: str,
) -> bool:
    """Add an open review flag unless one already exists. Returns True if added."""
    try:
        conn.execute(
            "INSERT INTO review_flags(doc_key, created_at, reason, evidence, status)"
            " VALUES (?, ?, ?, ?, 'open')",
            (key, now, reason, evidence),
        )
        return True
    except sqlite3.IntegrityError:
        return False


def resolve_review_flags(conn: sqlite3.Connection, key: str, reasons: list[str]) -> None:
    """Close open flags whose reason no longer applies."""
    for reason in reasons:
        conn.execute(
            "UPDATE review_flags SET status='resolved' WHERE doc_key=? AND reason=? AND status='open'",
            (key, reason),
        )


def get_document(conn: sqlite3.Connection, key: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM documents WHERE doc_key=?", (key,)).fetchone()


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    out = {}
    for table in ("documents", "relationships", "revisions", "review_flags", "date_mentions"):
        out[table] = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
    return out


def dump_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
