"""Budget ledger: reserve worst-case cost before each call, reconcile after.

Hard stop at a monthly cap. Serverless inference is prepaid-only, so this
ledger is the primary control; the DO balance running out is the backstop.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

MONTHLY_CAP_USD = 20.00


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def current_month() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


class BudgetExceeded(RuntimeError):
    pass


def month_spend(conn: sqlite3.Connection, month: str | None = None) -> float:
    """Worst-case committed spend for a month.

    Reserved-but-unreconciled entries count at their reserve; reconciled
    entries count at actual cost.
    """
    month = month or current_month()
    row = conn.execute(
        "SELECT COALESCE(SUM(COALESCE(actual_usd, reserved_usd)), 0) AS total"
        " FROM budget_entries WHERE month=? AND status != 'voided'",
        (month,),
    ).fetchone()
    return float(row["total"])


def reserve(
    conn: sqlite3.Connection,
    model: str,
    doc_key: str | None,
    purpose: str,
    reserved_usd: float,
    cap: float = MONTHLY_CAP_USD,
) -> int:
    """Reserve worst-case cost. Raises BudgetExceeded if the cap would break."""
    month = current_month()
    projected = month_spend(conn, month) + reserved_usd
    if projected > cap:
        raise BudgetExceeded(
            f"monthly cap ${cap:.2f} would be exceeded: spent/reserved "
            f"${month_spend(conn, month):.4f} + reserve ${reserved_usd:.4f}"
        )
    cur = conn.execute(
        "INSERT INTO budget_entries(created_at, month, model, doc_key, purpose,"
        " reserved_usd, status) VALUES (?,?,?,?,?,?, 'reserved')",
        (utcnow(), month, model, doc_key, purpose, reserved_usd),
    )
    conn.commit()
    return int(cur.lastrowid)


def reconcile(
    conn: sqlite3.Connection,
    entry_id: int,
    actual_usd: float,
    input_tokens: int,
    output_tokens: int,
) -> None:
    conn.execute(
        "UPDATE budget_entries SET actual_usd=?, input_tokens=?, output_tokens=?,"
        " status='reconciled' WHERE id=?",
        (actual_usd, input_tokens, output_tokens, entry_id),
    )
    conn.commit()


def void(conn: sqlite3.Connection, entry_id: int) -> None:
    """Release a reservation when the call never happened."""
    conn.execute("UPDATE budget_entries SET status='voided' WHERE id=?", (entry_id,))
    conn.commit()
