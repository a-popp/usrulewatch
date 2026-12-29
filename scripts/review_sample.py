"""Build the Milestone 1 review sample.

Selects up to 20 documents covering every conflict/deadline-status type and
writes a Markdown report the human reviewer can check against the live
Federal Register pages.
"""

from __future__ import annotations

import sys

from usrulewatch.db import connect

QUERIES = [
    ("deadline-conflict", "deadline_status='conflict' AND is_listed=1", 4),
    ("wrong-year / unresolved", "deadline_status='unresolved'", 3),
    ("api-only deadline", "deadline_status='api-only' AND is_listed=1", 3),
    ("text-only deadline", "deadline_status='text-only' AND is_listed=1", 2),
    ("confirmed deadline", "deadline_status='confirmed' AND is_listed=1", 4),
    ("withdrawal", "doc_key IN (SELECT doc_key FROM review_flags WHERE reason='withdrawal')", 2),
    ("correction", "is_correction=1", 2),
    ("no dates", "deadline_status='none' AND is_listed=1 AND type='Proposed Rule'", 1),
]


def main(db_path: str = "var/usrulewatch.sqlite", out_path: str = "review-sample.md") -> int:
    conn = connect(db_path)
    lines = ["# Milestone 1 review sample", ""]
    lines.append(
        "Verify each item against its Federal Register page (html_url). "
        "Check: is the displayed comment deadline the earliest upcoming general "
        "comment date? Are reply/paperwork deadlines excluded? Are conflicts "
        "flagged correctly?"
    )
    lines.append("")
    total = 0
    for label, where, limit in QUERIES:
        rows = conn.execute(
            f"SELECT * FROM documents WHERE {where} ORDER BY publication_date DESC LIMIT ?",
            (limit,),
        ).fetchall()
        if not rows:
            continue
        lines.append(f"## {label}")
        lines.append("")
        for row in rows:
            total += 1
            lines.append(f"### {row['document_number']} — {(row['title'] or '')[:80]}")
            lines.append("")
            url = row["html_url"] or ""
            if url and not url.startswith("http"):
                url = "https://www.federalregister.gov" + url
            lines.append(f"- url: {url}")
            lines.append(f"- type: {row['type']}  action: {row['action']}")
            lines.append(f"- published: {row['publication_date']}")
            lines.append(f"- dates text: {row['dates_text']}")
            lines.append(f"- api comments_close_on: {row['api_comments_close_on']}")
            lines.append(f"- api effective_on: {row['api_effective_on']}")
            lines.append(
                f"- **displayed deadline: {row['display_comment_deadline']}** "
                f"({row['deadline_status']})"
            )
            lines.append(f"- displayed effective: {row['display_effective_on']}")
            if row['deadline_evidence']:
                lines.append(f"- evidence: {row['deadline_evidence']}")
            flags = conn.execute(
                "SELECT reason, evidence FROM review_flags WHERE doc_key=? AND status='open'",
                (row["doc_key"],),
            ).fetchall()
            for flag in flags:
                lines.append(f"- flag: **{flag['reason']}** — {(flag['evidence'] or '')[:200]}")
            mentions = conn.execute(
                "SELECT date, kind FROM date_mentions WHERE doc_key=? ORDER BY date",
                (row["doc_key"],),
            ).fetchall()
            if mentions:
                kinds = ", ".join(f"{m['date']} ({m['kind']})" for m in mentions)
                lines.append(f"- date mentions: {kinds}")
            lines.append("")
    lines.insert(2, f"{total} documents across {sum(1 for q in QUERIES)} categories.\n")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    print(f"wrote {out_path} with {total} documents")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
