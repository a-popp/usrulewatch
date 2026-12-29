"""Extract preamble sections from Federal Register full-text XML.

The XML labels the DATES section ``EFFDATE`` even in proposed rules — the
tag names are structural, not semantic. Sections extracted: SUM (summary),
EFFDATE (dates), ADD (addresses), SUPLINF (supplementary/background).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

SECTION_TAGS = {
    "SUM": "summary",
    "EFFDATE": "dates",
    "ADD": "addresses",
    "SUPLINF": "supplementary",
}


@dataclass(frozen=True)
class PreambleSections:
    summary: str | None
    dates: str | None
    addresses: str | None
    supplementary: str | None


def _text_of(element: ET.Element) -> str:
    raw = " ".join(part.strip() for part in element.itertext() if part.strip())
    return re.sub(r"\s+", " ", raw).strip()


def parse_preamble(xml_bytes: bytes) -> PreambleSections:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return PreambleSections(None, None, None, None)
    preamb = root.find("PREAMB")
    if preamb is None:
        return PreambleSections(None, None, None, None)
    found: dict[str, str | None] = {value: None for value in SECTION_TAGS.values()}
    for child in preamb:
        tag = child.tag.split("}")[-1].upper()
        if tag in SECTION_TAGS:
            found[SECTION_TAGS[tag]] = _text_of(child) or None
    return PreambleSections(**found)
