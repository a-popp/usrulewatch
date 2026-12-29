"""Record live Federal Register API responses as test fixtures.

Run manually when fixtures need refreshing:  python scripts/record_fixtures.py
Never invoked by tests.
"""

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
BASE = "https://www.federalregister.gov/api/v1"

FIELDS = [
    "document_number", "type", "title", "abstract", "action", "dates",
    "publication_date", "comments_close_on", "effective_on", "correction_of",
    "corrections", "related_documents", "agencies", "dockets", "cfr_references",
    "comment_url", "regulations_dot_gov_info", "html_url", "pdf_url",
    "raw_text_url", "full_text_xml_url", "citation", "docket_ids",
    "regulation_id_numbers", "significant", "start_page", "end_page", "subtype",
]

# Documents chosen because each exhibits a behavior the data model must handle.
DOCUMENTS = [
    "2026-26380",  # reply deadline in comments_close_on; bad effective_on
    "2026-26227",  # clean proposed rule; regs.gov end date differs by a day
    "2026-26231",  # clean final rule with linked NPRM progression
    "C1-2026-17108",  # printing correction, sparse fields
    "2026-17108",  # original of the correction pair
    "2026-26178",  # agency correction, null correction_of
    "2026-25869",  # extension with wrong year in agency text
    "2026-24698",  # withdrawal of a direct final rule
]

XML_DOCUMENTS = ["2026-26380", "2026-26227", "2026-26231", "2026-26178", "2026-25869"]


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "usrulewatch-fixture-recorder/0.1"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def document_url(number: str) -> str:
    query = urllib.parse.urlencode({"fields[]": FIELDS}, doseq=True)
    return f"{BASE}/documents/{number}.json?{query}"


def main() -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    for number in DOCUMENTS:
        payload = json.loads(get(document_url(number)))
        out = FIXTURES / f"doc_{number.replace('/', '_')}.json"
        out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"recorded {out.name}")
        time.sleep(0.5)

    for number in XML_DOCUMENTS:
        year_month_day = "-"
        meta = json.loads((FIXTURES / f"doc_{number}.json").read_text(encoding="utf-8"))
        url = meta.get("full_text_xml_url")
        if not url:
            print(f"no xml url for {number}")
            continue
        xml = get(url)
        out = FIXTURES / f"xml_{number}.xml"
        out.write_bytes(xml)
        print(f"recorded {out.name} ({len(xml)} bytes)")
        time.sleep(0.5)

    # One real search response page, small, for pagination/envelope shape tests.
    params = {
        "conditions[type][]": ["RULE", "PRORULE"],
        "conditions[publication_date][is]": "2026-12-23",
        "per_page": "20",
        "order": "oldest",
        "fields[]": FIELDS,
    }
    url = f"{BASE}/documents.json?{urllib.parse.urlencode(params, doseq=True)}"
    payload = json.loads(get(url))
    out = FIXTURES / "search_2026-12-23.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"recorded {out.name} ({payload.get('count')} total results)")
    print(year_month_day)  # silence linter about the unused placeholder


if __name__ == "__main__":
    main()
