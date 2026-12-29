"""Text sanitization, XML escaping, language detection, and HTTP fetching."""

from __future__ import annotations

import html
from urllib.parse import urlparse

import httpx

from sony_reader_press.constants import (
    HTTP_TIMEOUT_SECONDS,
    INVALID_XML_RE,
    JAPANESE_CHAR_RE,
    USER_AGENT,
)


def clean_xml_text(text: str) -> str:
    """Remove characters illegal in XML 1.0."""
    return INVALID_XML_RE.sub("", text)


def escape_xml_text(text: str) -> str:
    """Sanitize and escape text for XML/XHTML element content."""
    return html.escape(clean_xml_text(text), quote=False)


def escape_xml_attr(text: str) -> str:
    """Sanitize and escape text for XML/XHTML attribute values."""
    return html.escape(clean_xml_text(text), quote=True)


def detect_language(text: str) -> str:
    """Detect whether text is primarily Japanese or English."""
    return "ja" if JAPANESE_CHAR_RE.search(text) else "en"


def is_http_url(value: str) -> bool:
    """Return True if value is an HTTP or HTTPS URL with a network location."""
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def fetch_bytes(url: str) -> tuple[bytes, str]:
    """Fetch URL content and return (raw_bytes, content_type)."""
    with httpx.Client(
        follow_redirects=True,
        timeout=HTTP_TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        response = client.get(url)
        response.raise_for_status()
        return response.content, response.headers.get("content-type", "")
