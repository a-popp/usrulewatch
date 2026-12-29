import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load_doc(number: str) -> dict:
    return json.loads((FIXTURES / f"doc_{number}.json").read_text(encoding="utf-8"))


def load_xml(number: str) -> bytes:
    return (FIXTURES / f"xml_{number}.xml").read_bytes()


@pytest.fixture()
def conn():
    from usrulewatch.db import connect

    connection = connect(":memory:")
    yield connection
    connection.close()
