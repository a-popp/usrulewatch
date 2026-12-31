"""Production summarization: document selection and batch runner."""

from __future__ import annotations

import sqlite3
import sys

from . import budget
from .inference import InferenceClient, worst_case_cost
from .secrets_store import get_secret
from .summarize import (
    MAX_OUTPUT_TOKENS,
    PROMPT_VERSION,
    build_messages,
    estimate_tokens,
    summarize_document,
)

PRODUCTION_MODEL = "glm-5.3-flash"


def _eligible_rows(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT d.*, a.abbr AS agency_abbr,"
        " LENGTH(COALESCE((SELECT supplementary FROM document_text WHERE doc_key=d.doc_key), ''))"
        "   AS supp_len"
        " FROM documents d"
        " JOIN document_text dt ON dt.doc_key = d.doc_key"
        " LEFT JOIN ("
        "   SELECT da.doc_key, MIN(a.slug) AS abbr"
        "   FROM document_agencies da JOIN agencies a ON a.id = da.agency_id"
        "   GROUP BY da.doc_key"
        " ) a ON a.doc_key = d.doc_key"
        " WHERE d.is_listed = 1 AND d.abstract IS NOT NULL AND d.abstract != ''"
        " ORDER BY d.publication_date DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def already_summarized(conn: sqlite3.Connection, model: str) -> set:
    rows = conn.execute(
        "SELECT doc_key FROM summaries WHERE model=? AND prompt_version=? AND validation='pass'",
        (model, PROMPT_VERSION),
    ).fetchall()
    return {r["doc_key"] for r in rows}


def select_eval_documents(conn: sqlite3.Connection, n: int, model: str = PRODUCTION_MODEL) -> list[dict]:
    """Stratified selection: deadline-shape diversity first, then agency fill.

    Priority buckets: text-only (objection windows), conflict, truncated-input
    candidates (long supplementary sections), then round-robin across agencies.
    """
    done = already_summarized(conn, model)
    pool = [r for r in _eligible_rows(conn) if r["doc_key"] not in done]
    if not pool:
        return []

    picked: list[dict] = []
    seen: set = set()

    def take(candidates):
        for doc in candidates:
            if len(picked) >= n:
                return
            if doc["doc_key"] not in seen:
                picked.append(doc)
                seen.add(doc["doc_key"])

    take([d for d in pool if d["deadline_status"] == "text-only"])
    take([d for d in pool if d["deadline_status"] == "conflict"][:6])
    take(sorted(pool, key=lambda d: -(d["supp_len"] or 0))[:4])

    by_agency: dict[str, list] = {}
    for doc in pool:
        by_agency.setdefault(doc["agency_abbr"] or "?", []).append(doc)
    agencies = sorted(by_agency, key=lambda a: -len(by_agency[a]))
    pass_num = 0
    while len(picked) < n and pass_num < 100:
        progressed = False
        for agency in agencies:
            if pass_num < len(by_agency[agency]):
                take([by_agency[agency][pass_num]])
                progressed = True
        if not progressed:
            break
        pass_num += 1
    return picked[:n]


def get_sections(conn: sqlite3.Connection, doc_key: str) -> dict | None:
    row = conn.execute(
        "SELECT summary, dates, addresses, supplementary FROM document_text WHERE doc_key=?",
        (doc_key,),
    ).fetchone()
    return dict(row) if row else None


def estimate_cost(conn: sqlite3.Connection, docs: list[dict], model: str) -> float:
    total = 0.0
    for doc in docs:
        sections = get_sections(conn, doc["doc_key"])
        messages, _pi = build_messages(doc, sections)
        n_est = estimate_tokens(messages[0]["content"] + messages[1]["content"])
        total += worst_case_cost(model, n_est, MAX_OUTPUT_TOKENS)
    return total


def run_summarize(
    conn: sqlite3.Connection,
    docs: list[dict],
    model: str = PRODUCTION_MODEL,
    cap: float = budget.MONTHLY_CAP_USD,
) -> dict:
    key = get_secret("do-model-access-key")
    stats: dict = {"calls": 0, "pass": 0, "fail": 0, "cached": 0, "errors": 0, "cost": 0.0}
    with InferenceClient(key) as client:
        for doc in docs:
            sections = get_sections(conn, doc["doc_key"])
            try:
                result = summarize_document(conn, client, doc, sections, model, cap=cap)
            except budget.BudgetExceeded as exc:
                print(f"budget stop: {exc}", file=sys.stderr)
                stats["budget_stopped"] = True
                break
            except Exception as exc:  # noqa: BLE001 - record and continue
                print(f"error {doc['doc_key']}: {exc}", file=sys.stderr)
                stats["errors"] += 1
                continue
            stats[result["status"]] = stats.get(result["status"], 0) + 1
            if result["status"] != "cached":
                stats["calls"] += 1
                stats["cost"] += result.get("cost_usd", 0.0)
                print(f"  {doc['doc_key']:<28} {result['status']}"
                      + (" (truncated input)" if result.get("truncated") else ""))
    stats["month_spend"] = budget.month_spend(conn)
    return stats
