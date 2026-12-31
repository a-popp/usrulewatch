"""Model bake-off: run varied documents across candidate models.

Document selection favors diversity: round-robin across agencies, mixing
types and lengths, only documents that have preamble text extracted.
The cost estimate is shown and interactively confirmed before any spend.
"""

from __future__ import annotations

import sqlite3
import sys

from . import budget
from .inference import BAKEOFF_MODELS, InferenceClient, worst_case_cost
from .secrets_store import get_secret
from .summarize import MAX_OUTPUT_TOKENS, build_messages, estimate_tokens, summarize_document


def select_bakeoff_documents(conn: sqlite3.Connection, n: int = 15) -> list[dict]:
    """Pick n varied documents: round-robin across agencies, mixed types.

    Eligible: listed rules/proposed rules with an abstract and extracted
    preamble text — the inputs summarization actually depends on.
    """
    rows = conn.execute(
        "SELECT d.*, a.abbr AS agency_abbr"
        " FROM documents d"
        " JOIN document_text dt ON dt.doc_key = d.doc_key"
        " LEFT JOIN ("
        "   SELECT da.doc_key, MIN(a.slug) AS abbr"
        "   FROM document_agencies da JOIN agencies a ON a.id = da.agency_id"
        "   GROUP BY da.doc_key"
        " ) a ON a.doc_key = d.doc_key"
        " WHERE d.is_listed = 1 AND d.abstract IS NOT NULL AND d.abstract != ''"
        " ORDER BY a.abbr, d.publication_date DESC"
    ).fetchall()

    by_agency: dict[str, list] = {}
    for row in rows:
        by_agency.setdefault(row["agency_abbr"] or "?", []).append(dict(row))

    picked: list[dict] = []
    # Round-robin: one per agency per pass, alternating type preference
    # so the sample mixes rules and proposed rules.
    agencies = sorted(by_agency, key=lambda a: -len(by_agency[a]))
    pass_num = 0
    while len(picked) < n and pass_num < 50:
        progressed = False
        for agency in agencies:
            pool = by_agency[agency]
            if pass_num < len(pool) and len(picked) < n:
                picked.append(pool[pass_num])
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


def estimate_bakeoff_cost(conn: sqlite3.Connection, docs: list[dict]) -> dict:
    """Worst-case cost: every doc x every model, full output, no cache hits."""
    per_model = {m: 0.0 for m in BAKEOFF_MODELS}
    for doc in docs:
        sections = get_sections(conn, doc["doc_key"])
        messages, _pi = build_messages(doc, sections)
        n_est = estimate_tokens(messages[0]["content"] + messages[1]["content"])
        for model in BAKEOFF_MODELS:
            per_model[model] += worst_case_cost(model, n_est, MAX_OUTPUT_TOKENS)
    total = sum(per_model.values())
    return {"per_model": per_model, "total": total, "n_calls": len(docs) * len(BAKEOFF_MODELS)}


def run_bakeoff(
    conn: sqlite3.Connection,
    n_docs: int = 15,
    dry_run: bool = False,
    cap: float = budget.MONTHLY_CAP_USD,
    yes: bool = False,
) -> dict:
    docs = select_bakeoff_documents(conn, n_docs)
    if not docs:
        return {"error": "no eligible documents found"}

    est = estimate_bakeoff_cost(conn, docs)
    print(f"bakeoff: {len(docs)} documents x {len(BAKEOFF_MODELS)} models"
          f" = {est['n_calls']} calls")
    for model, cost in est["per_model"].items():
        print(f"  worst-case {model:<22} ${cost:.4f}")
    print(f"  worst-case total: ${est['total']:.4f}")
    print(f"  month spend so far: ${budget.month_spend(conn):.4f} of ${cap:.2f} cap")

    if dry_run:
        return {"dry_run": True, "estimate": est, "docs": [d["doc_key"] for d in docs]}

    if not yes:
        answer = input("proceed with paid inference calls? [y/N] ")
        if answer.strip().lower() != "y":
            return {"aborted": True}

    key = get_secret("do-model-access-key")
    stats: dict = {"calls": 0, "pass": 0, "fail": 0, "cached": 0, "errors": 0, "cost": 0.0}
    with InferenceClient(key) as client:
        for model in BAKEOFF_MODELS:
            for doc in docs:
                sections = get_sections(conn, doc["doc_key"])
                try:
                    result = summarize_document(conn, client, doc, sections, model, cap=cap)
                except budget.BudgetExceeded as exc:
                    print(f"budget stop: {exc}", file=sys.stderr)
                    stats["budget_stopped"] = True
                    return stats
                except Exception as exc:  # noqa: BLE001 - record and continue
                    print(f"error {model} {doc['doc_key']}: {exc}", file=sys.stderr)
                    stats["errors"] += 1
                    continue
                stats[result["status"]] = stats.get(result["status"], 0) + 1
                if result["status"] != "cached":
                    stats["calls"] += 1
                    stats["cost"] += result.get("cost_usd", 0.0)
                print(f"  {model:<22} {doc['doc_key']:<28} {result['status']}")
    stats["month_spend"] = budget.month_spend(conn)
    return stats
