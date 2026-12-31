"""Backfill/update orchestration tests with a stubbed client."""

from conftest import load_doc, load_xml

from usrulewatch import db as dbmod
from usrulewatch.pipeline import backfill, update


class StubClient:
    """Serves fixture documents in response to searches."""

    def __init__(self, numbers, xml_failures=()):
        self.numbers = numbers
        self.searches = []
        self.xml_failures = set(xml_failures)

    def search(self, conditions, order="oldest"):
        self.searches.append(conditions)
        for n in self.numbers:
            yield load_doc(n)

    def get_document(self, number):
        return load_doc(number)

    def get_xml(self, url):
        for n in self.numbers:
            doc = load_doc(n)
            if doc.get("full_text_xml_url") == url:
                if n in self.xml_failures:
                    raise RuntimeError("xml boom")
                try:
                    return load_xml(n)
                except FileNotFoundError:
                    raise RuntimeError("no xml fixture") from None
        raise RuntimeError("unknown xml url")


def test_backfill_ingests_and_records_run(conn):
    client = StubClient(["2026-26227", "2026-26380", "C1-2026-17108"])
    stats = backfill(conn, client, days=90, overrides_path="nonexistent.toml", include_related=False)
    assert stats["errors"] == 0
    counts = dbmod.counts(conn)
    assert counts["documents"] == 3
    runs = conn.execute("SELECT status FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    assert runs["status"] == "ok"
    # weekly windows: 90 days / 7 ~= 13 searches plus the open-comment sweep
    assert len(client.searches) >= 13


def test_backfill_windows_are_weekly(conn):
    client = StubClient([])
    backfill(conn, client, days=14, overrides_path="nonexistent.toml", include_related=False)
    gtes = [
        c.get("conditions[publication_date][gte]")
        for c in client.searches
        if "conditions[publication_date][gte]" in c
    ]
    assert len(set(gtes)) == len(gtes)


def test_backfill_idempotent_second_run(conn):
    client = StubClient(["2026-26227", "2026-26380"])
    backfill(conn, client, days=90, overrides_path="nonexistent.toml", include_related=False)
    counts_before = dbmod.counts(conn)
    backfill(conn, client, days=90, overrides_path="nonexistent.toml", include_related=False)
    counts_after = dbmod.counts(conn)
    assert counts_before["documents"] == counts_after["documents"]
    assert counts_before["revisions"] == counts_after["revisions"]


def test_xml_failure_does_not_fail_document(conn):
    client = StubClient(["2026-26227"], xml_failures=["2026-26227"])
    stats = backfill(conn, client, days=7, overrides_path="nonexistent.toml", include_related=False)
    # xml failure is logged, not counted as document error
    assert stats["errors"] == 0
    assert dbmod.counts(conn)["documents"] == 1


def test_update_rechecks_open_documents(conn):
    client = StubClient(["2026-26227"])
    backfill(conn, client, days=7, overrides_path="nonexistent.toml", include_related=False)
    update(conn, client, overrides_path="nonexistent.toml", include_related=False)
    row = conn.execute("SELECT last_seen FROM documents").fetchone()
    assert row is not None


def test_failed_run_recorded(conn):
    class BoomClient(StubClient):
        def search(self, conditions, order="oldest"):
            raise RuntimeError("api down")
            yield

    client = BoomClient([])
    try:
        backfill(conn, client, days=7, overrides_path="nonexistent.toml", include_related=False)
    except RuntimeError:
        pass
    run = conn.execute("SELECT status FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    assert run["status"] == "failed"
    # database still usable afterwards
    client2 = StubClient(["2026-26227"])
    stats = backfill(conn, client2, days=7, overrides_path="nonexistent.toml", include_related=False)
    assert stats["errors"] == 0
