"""usrulewatch command line interface."""

from __future__ import annotations

import argparse
import getpass
import sys

from . import db as dbmod
from .fr_api import Client
from .pipeline import backfill, reprocess, update
from .secrets_store import KNOWN_SECRETS, delete_secret, secret_source, store_secret

DEFAULT_DB = "var/usrulewatch.sqlite"


def _open(args):
    return dbmod.connect(args.db)


def cmd_backfill(args) -> int:
    conn = _open(args)
    with Client() as client:
        stats = backfill(conn, client, days=args.days, overrides_path=args.overrides)
    print(f"backfill complete: {stats}")
    return 0 if stats["errors"] == 0 else 1


def cmd_reprocess(args) -> int:
    conn = _open(args)
    stats = reprocess(conn)
    print(f"reprocess complete: {stats}")
    return 0 if stats["errors"] == 0 else 1


def cmd_refresh_text(args) -> int:
    """Re-fetch full-text XML for cached documents and re-parse sections.

    Needed when the parser improves: XML content is unchanged, so the
    hash-skip alone would never re-extract. store_document_text re-parses
    whenever the stored parser_version is stale, so this only rewrites
    rows that actually benefit.
    """
    import json
    import time

    from .ingest import store_document_text

    conn = _open(args)
    rows = conn.execute(
        "SELECT d.doc_key, d.raw_json FROM documents d"
        " JOIN document_text t ON t.doc_key = d.doc_key"
    ).fetchall()
    refetched = reparsed = errors = 0
    with Client() as client:
        for i, row in enumerate(rows):
            url = json.loads(row["raw_json"]).get("full_text_xml_url")
            if not url:
                continue
            if i:
                time.sleep(args.delay)
            try:
                xml_bytes = client.get_xml(url)
            except Exception as exc:  # noqa: BLE001 - record and continue
                print(f"  xml fetch failed for {row['doc_key']}: {exc}")
                errors += 1
                continue
            refetched += 1
            with conn:
                if store_document_text(conn, row["doc_key"], xml_bytes):
                    reparsed += 1
            if refetched % 100 == 0:
                print(f"  progress: {refetched}/{len(rows)} fetched, {reparsed} re-parsed")
    print(f"refresh-text complete: {refetched} fetched, {reparsed} re-parsed, {errors} errors")
    return 0 if errors == 0 else 1


def cmd_update(args) -> int:
    conn = _open(args)
    with Client() as client:
        stats = update(conn, client, overrides_path=args.overrides)
    print(f"update complete: {stats}")
    return 0 if stats["errors"] == 0 else 1


def cmd_review_list(args) -> int:
    conn = _open(args)
    rows = conn.execute(
        "SELECT rf.id, rf.doc_key, rf.reason, rf.created_at, d.title"
        " FROM review_flags rf LEFT JOIN documents d ON d.doc_key = rf.doc_key"
        " WHERE rf.status = ? ORDER BY rf.created_at",
        (args.status,),
    ).fetchall()
    for row in rows:
        title = (row["title"] or "")[:60]
        print(f"{row['id']:>5}  {row['reason']:<22}  {row['doc_key']:<28}  {title}")
    print(f"{len(rows)} {args.status} review flags")
    return 0


def cmd_review_show(args) -> int:
    conn = _open(args)
    row = conn.execute(
        "SELECT * FROM review_flags WHERE id=?", (args.id,)
    ).fetchone()
    if row is None:
        print(f"no review flag with id {args.id}", file=sys.stderr)
        return 1
    print(f"flag {row['id']}: {row['reason']} on {row['doc_key']} ({row['status']})")
    print(f"created: {row['created_at']}")
    print(f"evidence: {row['evidence']}")
    doc = dbmod.get_document(conn, row["doc_key"])
    if doc is not None:
        print()
        print(f"title:     {doc['title']}")
        print(f"type:      {doc['type']}  action: {doc['action']}")
        print(f"published: {doc['publication_date']}")
        print(f"dates:     {doc['dates_text']}")
        print(f"api comments_close_on: {doc['api_comments_close_on']}")
        print(f"api effective_on:      {doc['api_effective_on']}")
        print(f"display deadline:      {doc['display_comment_deadline']} ({doc['deadline_status']})")
        print(f"display effective:     {doc['display_effective_on']}")
        mentions = conn.execute(
            "SELECT date, kind, sentence FROM date_mentions WHERE doc_key=? ORDER BY date",
            (row["doc_key"],),
        ).fetchall()
        if mentions:
            print()
            print("date mentions:")
            for m in mentions:
                print(f"  {m['date']}  {m['kind']:<10}  {m['sentence'][:100]}")
    return 0


def cmd_review_resolve(args) -> int:
    conn = _open(args)
    with conn:
        cur = conn.execute(
            "UPDATE review_flags SET status='resolved' WHERE id=? AND status='open'",
            (args.id,),
        )
    if cur.rowcount == 0:
        print(f"no open review flag with id {args.id}", file=sys.stderr)
        return 1
    print(f"flag {args.id} resolved")
    return 0


def cmd_report(args) -> int:
    conn = _open(args)
    counts = dbmod.counts(conn)
    print("usrulewatch database report")
    print(f"  documents:     {counts['documents']}")
    print(f"  relationships: {counts['relationships']}")
    print(f"  revisions:     {counts['revisions']}")
    print(f"  review flags:  {counts['review_flags']}")
    print(f"  date mentions: {counts['date_mentions']}")
    print()
    rows = conn.execute(
        "SELECT deadline_status, COUNT(*) AS n FROM documents WHERE is_listed=1"
        " GROUP BY deadline_status ORDER BY n DESC"
    ).fetchall()
    print("listed documents by deadline status:")
    for row in rows:
        print(f"  {row['deadline_status'] or 'null':<12}  {row['n']}")
    print()
    rows = conn.execute(
        "SELECT reason, COUNT(*) AS n FROM review_flags WHERE status='open'"
        " GROUP BY reason ORDER BY n DESC"
    ).fetchall()
    print("open review flags by reason:")
    for row in rows:
        print(f"  {row['reason']:<24}  {row['n']}")
    runs = conn.execute(
        "SELECT command, started_at, status FROM runs ORDER BY id DESC LIMIT 5"
    ).fetchall()
    print()
    print("recent runs:")
    for run in runs:
        print(f"  {run['started_at']}  {run['command']:<24}  {run['status']}")
    return 0


def cmd_secrets_set(args) -> int:
    if args.name not in KNOWN_SECRETS:
        print(f"unknown secret {args.name!r}; known: {', '.join(KNOWN_SECRETS)}", file=sys.stderr)
        return 1
    entered = getpass.getpass(f"enter value for {args.name} (not echoed): ")
    if not entered.strip():
        print("empty value; nothing stored", file=sys.stderr)
        return 1
    store_secret(args.name, entered.strip())
    print(f"{args.name} stored in the OS keyring (never written to disk)")
    return 0


def cmd_secrets_status(args) -> int:
    configured_count = 0
    for name in KNOWN_SECRETS:
        if secret_source(name) is not None:
            configured_count += 1
    total = len(KNOWN_SECRETS)
    print(f"secrets configured: {configured_count}/{total}")
    print(f"secrets not found: {total - configured_count}/{total}")
    return 0


def cmd_secrets_delete(args) -> int:
    if delete_secret(args.name):
        print(f"{args.name} removed from the OS keyring")
    else:
        print(f"{args.name} was not in the OS keyring")
    return 0


def cmd_bakeoff(args) -> int:
    from .bakeoff import run_bakeoff

    conn = _open(args)
    stats = run_bakeoff(
        conn,
        n_docs=args.docs,
        dry_run=args.dry_run,
        cap=args.cap,
        yes=args.yes,
    )
    print(f"bakeoff: {stats}")
    return 0


def cmd_summarize(args) -> int:
    from .production import estimate_cost, run_summarize, select_eval_documents

    conn = _open(args)
    docs = select_eval_documents(conn, args.docs, model=args.model)
    if not docs:
        print("no eligible documents found")
        return 1
    est = estimate_cost(conn, docs, args.model)
    print(f"summarize: {len(docs)} documents on {args.model}, worst-case ${est:.4f}")
    if args.dry_run:
        for doc in docs:
            print(f"  {doc['doc_key']:<28} {str(doc['deadline_status']):<12}"
                  f" {(doc['title'] or '')[:60]}")
        return 0
    if not args.yes:
        answer = input("proceed with paid inference calls? [y/N] ")
        if answer.strip().lower() != "y":
            print("aborted")
            return 1
    stats = run_summarize(conn, docs, model=args.model, cap=args.cap)
    print(f"summarize complete: {stats}")
    return 0 if stats.get("errors", 0) == 0 else 1


def cmd_bakeoff_report(args) -> int:
    from .bakeoff_report import write_reports

    conn = _open(args)
    comp_path, packet_path = write_reports(conn)
    print(f"wrote {comp_path}")
    print(f"wrote {packet_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="usrulewatch")
    parser.add_argument("--db", default=DEFAULT_DB, help="sqlite database path")
    parser.add_argument("--overrides", default="overrides.toml", help="overrides file path")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("backfill", help="ingest the last N days of documents")
    p.add_argument("--days", type=int, default=90)
    p.set_defaults(func=cmd_backfill)

    p = sub.add_parser("update", help="ingest recent documents and recheck open items")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("reprocess", help="recompute derived data from stored raw json")
    p.set_defaults(func=cmd_reprocess)

    p = sub.add_parser(
        "refresh-text", help="re-fetch full-text XML and re-parse preamble sections"
    )
    p.add_argument("--delay", type=float, default=0.4, help="seconds between XML fetches")
    p.set_defaults(func=cmd_refresh_text)

    p = sub.add_parser("review", help="review queue operations")
    rsub = p.add_subparsers(dest="review_command", required=True)
    pl = rsub.add_parser("list", help="list review flags")
    pl.add_argument("--status", default="open", choices=["open", "resolved"])
    pl.set_defaults(func=cmd_review_list)
    ps = rsub.add_parser("show", help="show one review flag with document context")
    ps.add_argument("id", type=int)
    ps.set_defaults(func=cmd_review_show)
    pr = rsub.add_parser("resolve", help="mark a review flag resolved")
    pr.add_argument("id", type=int)
    pr.set_defaults(func=cmd_review_resolve)

    p = sub.add_parser("report", help="database summary")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("secrets", help="manage secrets in the OS keyring")
    ssub = p.add_subparsers(dest="secrets_command", required=True)
    ps = ssub.add_parser("set", help="store a secret in the OS keyring")
    ps.add_argument("name")
    ps.set_defaults(func=cmd_secrets_set)
    ps = ssub.add_parser("status", help="show where each secret resolves from")
    ps.set_defaults(func=cmd_secrets_status)
    ps = ssub.add_parser("delete", help="remove a secret from the OS keyring")
    ps.add_argument("name")
    ps.set_defaults(func=cmd_secrets_delete)

    p = sub.add_parser("bakeoff", help="run the model bake-off over varied documents")
    p.add_argument("--docs", type=int, default=15)
    p.add_argument("--cap", type=float, default=20.0, help="monthly budget cap in USD")
    p.add_argument("--dry-run", action="store_true", help="cost estimate only, no calls")
    p.add_argument("--yes", action="store_true", help="spend without interactive confirmation")
    p.set_defaults(func=cmd_bakeoff)

    p = sub.add_parser("bakeoff-report", help="write bake-off comparison and review packet")
    p.set_defaults(func=cmd_bakeoff_report)

    p = sub.add_parser("summarize", help="summarize documents with the production model")
    p.add_argument("--docs", type=int, default=35)
    p.add_argument("--model", default="glm-5.3-flash")
    p.add_argument("--cap", type=float, default=20.0, help="monthly budget cap in USD")
    p.add_argument("--dry-run", action="store_true", help="selection and cost estimate only")
    p.add_argument("--yes", action="store_true", help="spend without interactive confirmation")
    p.set_defaults(func=cmd_summarize)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
