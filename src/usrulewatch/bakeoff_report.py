"""Bake-off comparison report: pass rates, costs, failure kinds, review packet."""

from __future__ import annotations

import json
import sqlite3
from collections import Counter

from .summarize import PROMPT_VERSION


def comparison(conn: sqlite3.Connection) -> dict:
    """Aggregate per-model stats from the summaries table."""
    rows = conn.execute(
        "SELECT model, validation, cost_usd, input_tokens, output_tokens,"
        " validation_detail, truncated_input FROM summaries WHERE prompt_version=?",
        (PROMPT_VERSION,),
    ).fetchall()

    models: dict[str, dict] = {}
    for row in rows:
        m = models.setdefault(row["model"], {
            "total": 0, "pass": 0, "fail": 0, "cost": 0.0,
            "input_tokens": 0, "output_tokens": 0, "truncated": 0,
            "failure_kinds": Counter(),
        })
        m["total"] += 1
        if row["validation"] == "pass":
            m["pass"] += 1
        else:
            m["fail"] += 1
        m["cost"] += row["cost_usd"] or 0.0
        m["input_tokens"] += row["input_tokens"] or 0
        m["output_tokens"] += row["output_tokens"] or 0
        m["truncated"] += row["truncated_input"] or 0
        if row["validation_detail"]:
            for part in row["validation_detail"].split("; "):
                kind = part.split(":")[0].split(" (")[0][:60]
                m["failure_kinds"][kind] += 1
    for m in models.values():
        m["failure_kinds"] = dict(m["failure_kinds"].most_common(8))
    return models


def render_comparison(models: dict) -> str:
    lines = ["# Bake-off comparison", ""]
    lines.append("| model | pass | fail | pass rate | cost | tokens in/out | truncated |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for model, m in sorted(models.items()):
        rate = f"{100.0 * m['pass'] / m['total']:.0f}%" if m["total"] else "-"
        lines.append(
            f"| {model} | {m['pass']} | {m['fail']} | {rate} | ${m['cost']:.4f}"
            f" | {m['input_tokens']}/{m['output_tokens']} | {m['truncated']} |"
        )
    lines.append("")
    for model, m in sorted(models.items()):
        if m["failure_kinds"]:
            lines.append(f"## {model} failure kinds")
            lines.append("")
            for kind, count in m["failure_kinds"].items():
                lines.append(f"- ({count}x) {kind}")
            lines.append("")
    return "\n".join(lines)


def render_review_packet(
    conn: sqlite3.Connection, limit_docs: int | None = None, model: str | None = None
) -> str:
    """Side-by-side summaries per document for human readability review."""
    if model:
        docs = conn.execute(
            "SELECT DISTINCT s.doc_key, d.title, d.type, d.document_number"
            " FROM summaries s JOIN documents d ON d.doc_key = s.doc_key"
            " WHERE s.model=? AND s.prompt_version=?"
            " ORDER BY d.publication_date DESC",
            (model, PROMPT_VERSION),
        ).fetchall()
    else:
        docs = conn.execute(
            "SELECT DISTINCT s.doc_key, d.title, d.type, d.document_number"
            " FROM summaries s JOIN documents d ON d.doc_key = s.doc_key"
            " ORDER BY d.publication_date DESC"
        ).fetchall()
    if limit_docs:
        docs = docs[:limit_docs]

    lines = ["# Bake-off review packet", ""]
    lines.append(
        "Read for plain-language quality: is it accurate, concrete, and free of "
        "marketing filler? Would a non-lawyer understand what they can do?"
    )
    for doc in docs:
        lines.append("")
        lines.append("---")
        lines.append("")
        lines.append(f"## {doc['title']}")
        lines.append("")
        lines.append(f"`{doc['document_number']}` — {doc['type']}")
        if model:
            rows = conn.execute(
                "SELECT * FROM summaries WHERE doc_key=? AND prompt_version=? AND model=?"
                " ORDER BY model",
                (doc["doc_key"], PROMPT_VERSION, model),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM summaries WHERE doc_key=? AND prompt_version=? ORDER BY model",
                (doc["doc_key"], PROMPT_VERSION),
            ).fetchall()
        for row in rows:
            lines.append("")
            lines.append(f"### {row['model']} — {row['validation']}")
            lines.append("")
            if row["validation"] != "pass":
                lines.append(f"*validation failures: {row['validation_detail']}*")
                lines.append("")
            lines.append(f"**{row['headline'] or '(no headline)'}**")
            lines.append("")
            lines.append(row["summary"] or "(no summary)")
            lines.append("")
            topics = json.loads(row["topics"] or "[]")
            lines.append(f"topics: {', '.join(topics)}")
            evidence = json.loads(row["evidence"] or "[]")
            if evidence:
                lines.append("")
                lines.append("evidence:")
                for quote in evidence:
                    lines.append(f"> {quote}")
                    lines.append("")
    return "\n".join(lines)


def write_reports(conn: sqlite3.Connection, out_dir: str = ".") -> tuple[str, str]:
    from pathlib import Path

    comp = render_comparison(comparison(conn))
    packet = render_review_packet(conn)
    comp_path = Path(out_dir) / "bakeoff-comparison.md"
    packet_path = Path(out_dir) / "bakeoff-review-packet.md"
    comp_path.write_text(comp, encoding="utf-8")
    packet_path.write_text(packet, encoding="utf-8")

    production = render_review_packet(conn, model="glm-5.3-flash")
    prod_path = Path(out_dir) / "review-packet.md"
    prod_path.write_text(production, encoding="utf-8")
    return str(comp_path), str(packet_path)
