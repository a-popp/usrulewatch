"""API client tests: pagination, retry handling, field selection. Offline via httpx MockTransport."""

import httpx
import pytest

from usrulewatch.fr_api import Client, FederalRegisterError


def make_client(handler):
    transport = httpx.MockTransport(handler)
    return Client(transport=transport, sleep=lambda s: None)


def test_search_follows_next_page_url():
    pages = {
        "https://www.federalregister.gov/api/v1/documents.json": {
            "results": [{"document_number": "A"}],
            "next_page_url": "https://www.federalregister.gov/api/v1/documents.json?page=2",
        },
        "https://www.federalregister.gov/api/v1/documents.json?page=2": {
            "results": [{"document_number": "B"}],
            "next_page_url": None,
        },
    }

    def handler(request):
        if "page=2" in str(request.url):
            return httpx.Response(200, json=pages["https://www.federalregister.gov/api/v1/documents.json?page=2"])
        return httpx.Response(200, json=pages["https://www.federalregister.gov/api/v1/documents.json"])

    client = make_client(handler)
    results = list(client.search({}))
    assert [r["document_number"] for r in results] == ["A", "B"]


def test_retry_after_honored():
    calls = {"n": 0}
    waits = []

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "7"}, json={})
        return httpx.Response(200, json={"results": [], "next_page_url": None})

    transport = httpx.MockTransport(handler)
    client = Client(transport=transport, sleep=waits.append)
    list(client.search({}))
    assert calls["n"] == 2
    assert waits == [7.0]


def test_5xx_backoff_then_success():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(503, json={})
        return httpx.Response(200, json={"document_number": "X"})

    client = make_client(handler)
    doc = client.get_document("X")
    assert doc["document_number"] == "X"
    assert calls["n"] == 3


def test_4xx_raises_immediately():
    def handler(request):
        return httpx.Response(404, json={"error": "not found"})

    client = make_client(handler)
    with pytest.raises(FederalRegisterError):
        client.get_document("NOPE")


def test_gives_up_after_max_retries():
    def handler(request):
        return httpx.Response(500, json={})

    client = make_client(handler)
    client.max_retries = 3
    with pytest.raises(FederalRegisterError):
        client.get_document("X")


def test_fields_requested_explicitly():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"results": [], "next_page_url": None})

    client = make_client(handler)
    list(client.search({}))
    assert "fields" in seen["url"]
    assert "comments_close_on" in seen["url"]
    assert "regulations_dot_gov_info" in seen["url"]
