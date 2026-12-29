"""Federal Register API client.

Polite by default: sequential requests, descriptive User-Agent, honors
``Retry-After`` on 429 and bounded exponential backoff on server errors.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from typing import Any

import httpx

DEFAULT_BASE = "https://www.federalregister.gov/api/v1"
USER_AGENT = "usrulewatch/0.1 (+https://usrulewatch.org; contact@usrulewatch.org)"

# Explicit field list: request only what the data model uses.
FIELDS = [
    "document_number", "type", "title", "abstract", "action", "dates",
    "publication_date", "comments_close_on", "effective_on", "correction_of",
    "corrections", "related_documents", "agencies", "dockets", "cfr_references",
    "comment_url", "regulations_dot_gov_info", "html_url", "pdf_url",
    "raw_text_url", "full_text_xml_url", "citation", "docket_ids",
    "regulation_id_numbers", "significant", "start_page", "end_page", "subtype",
]


class FederalRegisterError(RuntimeError):
    pass


class Client:
    def __init__(
        self,
        base_url: str = DEFAULT_BASE,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 5,
        sleep=time.sleep,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            timeout=60.0,
            transport=transport,
            follow_redirects=True,
        )
        self.max_retries = max_retries
        self._sleep = sleep

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "Client":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _get(self, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                response = self._client.get(url, params=params)
            except httpx.TransportError as exc:
                last_error = exc
                self._sleep(min(2**attempt, 30))
                continue
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                wait = float(retry_after) if retry_after else min(2**attempt, 30)
                self._sleep(wait)
                continue
            if response.status_code >= 500:
                last_error = FederalRegisterError(f"server error {response.status_code} for {url}")
                self._sleep(min(2**attempt, 30))
                continue
            if response.status_code >= 400:
                raise FederalRegisterError(
                    f"HTTP {response.status_code} for {url}: {response.text[:300]}"
                )
            return response
        raise FederalRegisterError(f"giving up on {url}: {last_error}")

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> dict:
        return self._get(url, params=params).json()

    def search(self, conditions: dict[str, Any], order: str = "oldest") -> Iterator[dict]:
        """Yield documents matching conditions, following cursor pagination."""
        params: dict[str, Any] = {
            "per_page": "100",
            "order": order,
            "fields[]": FIELDS,
        }
        params.update(conditions)
        url = f"{self.base_url}/documents.json"
        while url:
            payload = self.get_json(url, params=params)
            params = None  # next_page_url carries its own parameters
            for result in payload.get("results", []):
                yield result
            url = payload.get("next_page_url")

    def get_document(self, document_number: str) -> dict:
        return self.get_json(
            f"{self.base_url}/documents/{document_number}.json", params={"fields[]": FIELDS}
        )

    def get_xml(self, url: str) -> bytes:
        return self._get(url).content


def type_conditions() -> dict[str, Any]:
    return {"conditions[type][]": ["RULE", "PRORULE"]}


def publication_window(start: str, end: str) -> dict[str, Any]:
    return {
        "conditions[publication_date][gte]": start,
        "conditions[publication_date][lte]": end,
    }


def open_for_comment_since(date_str: str) -> dict[str, Any]:
    """Undocumented but live-verified comment-date filter (Dec 2026)."""
    return {"conditions[comment_date][gte]": date_str}
