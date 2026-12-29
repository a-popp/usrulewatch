"""Manual review overrides (overrides.toml).

An override wins over automatic date selection, but only while the source
document is unchanged: each application records the source hash it was
reviewed against, and a hash change re-flags the document for review.
"""

from __future__ import annotations

import sqlite3
import tomllib
from pathlib import Path

from . import db as dbmod

OVERRIDABLE_FIELDS = {"display_comment_deadline", "display_effective_on"}


def load_overrides(path: str | Path) -> dict:
    path = Path(path)
    if not path.exists():
        return {}
    with path.open("rb") as fh:
        return tomllib.load(fh)


def apply_overrides(conn: sqlite3.Connection, overrides: dict, now: str) -> list[str]:
    """Apply overrides; return human-readable notes about what happened."""
    notes: list[str] = []
    for key, fields in (overrides.get("document") or {}).items():
        row = dbmod.get_document(conn, key)
        if row is None:
            notes.append(f"override for unknown document {key}; ignored")
            continue
        for field, value in fields.items():
            if field not in OVERRIDABLE_FIELDS:
                notes.append(f"{key}: field {field} is not overridable; ignored")
                continue
            existing = conn.execute(
                "SELECT source_hash FROM override_applications WHERE doc_key=? AND field=?",
                (key, field),
            ).fetchone()
            stale = existing is not None and existing["source_hash"] != row["source_hash"]
            if stale:
                dbmod.add_review_flag(
                    conn, key, "override-stale",
                    f"{field} override was reviewed against an older version of the document",
                    now,
                )
                notes.append(f"{key}: {field} override is stale; re-flagged for review")
                continue
            conn.execute(
                f"UPDATE documents SET {field}=? WHERE doc_key=?",
                (str(value), key),
            )
            conn.execute(
                "INSERT INTO override_applications(doc_key, field, value, source_hash, applied_at)"
                " VALUES (?,?,?,?,?)"
                " ON CONFLICT(doc_key, field) DO UPDATE SET value=excluded.value,"
                " source_hash=excluded.source_hash, applied_at=excluded.applied_at",
                (key, field, str(value), row["source_hash"], now),
            )
            notes.append(f"{key}: {field} overridden to {value}")
    return notes
