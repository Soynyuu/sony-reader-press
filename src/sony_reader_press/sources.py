"""Content extraction from web URLs, local files (MD/HTML/TXT), and RSS/Atom feeds."""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse

import markdown as md_lib
from bs4 import BeautifulSoup
from readability import Document

from sony_reader_press.constants import (
    FEED_SHORT_BODY_THRESHOLD,
    HTML_READABILITY_MIN_CHARS,
)
from sony_reader_press.images import ImageCollector
from sony_reader_press.models import Chapter, FeedEntry
from sony_reader_press.text import clean_xml_text, escape_xml_text, fetch_bytes, is_http_url
from sony_reader_press.xhtml import html_to_xhtml_body


def _extract_from_url(url: str, images: ImageCollector, no_images: bool) -> Chapter:
    raw_bytes, _ = fetch_bytes(url)
    raw_html = raw_bytes.decode("utf-8", errors="replace")
    doc = Document(raw_html)
    title = clean_xml_text(doc.short_title() or urlparse(url).netloc)
    summary_html = doc.summary(html_partial=True)
    body_xhtml = html_to_xhtml_body(summary_html, url, images, no_images)
    return Chapter(title=title, body_xhtml=body_xhtml, source=url)


def _extract_from_markdown(path: Path, text: str, images: ImageCollector, no_images: bool) -> Chapter:
    title = path.stem
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            title = stripped[2:].strip()
            break
    rendered_html = md_lib.markdown(text, extensions=["fenced_code", "tables", "toc"])
    body_xhtml = html_to_xhtml_body(rendered_html, path.parent, images, no_images)
    return Chapter(title=title, body_xhtml=body_xhtml, source=str(path))


def _extract_from_html(path: Path, text: str, images: ImageCollector, no_images: bool) -> Chapter:
    soup = BeautifulSoup(text, "lxml")
    title = soup.title.string.strip() if soup.title and soup.title.string else path.stem
    if soup.find("nav") or soup.find("article") or len(text) > HTML_READABILITY_MIN_CHARS:
        doc = Document(text)
        title = clean_xml_text(doc.short_title() or title)
        fragment = doc.summary(html_partial=True)
    else:
        fragment = text
    body_xhtml = html_to_xhtml_body(fragment, path.parent, images, no_images)
    return Chapter(title=title, body_xhtml=body_xhtml, source=str(path))


def _extract_from_plain_text(path: Path, text: str) -> Chapter:
    paragraphs = [
        f"<p>{escape_xml_text(paragraph.strip())}</p>"
        for paragraph in re.split(r"\n\s*\n", text)
        if paragraph.strip()
    ]
    body_xhtml = "\n".join(paragraphs) if paragraphs else "<p>(Empty file)</p>"
    return Chapter(title=path.stem, body_xhtml=body_xhtml, source=str(path))


def extract_chapter_from_source(
    src: str,
    images: ImageCollector,
    no_images: bool,
) -> Chapter:
    """Load an HTTP(S) URL or local file (.md, .html, .txt) into a Chapter."""
    if is_http_url(src):
        return _extract_from_url(src, images, no_images)

    path = Path(src).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {src}")

    text = path.read_text(encoding="utf-8", errors="replace")
    suffix = path.suffix.lower()

    if suffix in (".md", ".markdown"):
        return _extract_from_markdown(path, text, images, no_images)
    if suffix in (".html", ".htm"):
        return _extract_from_html(path, text, images, no_images)
    return _extract_from_plain_text(path, text)


def _local_xml_name(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _parse_rss_feed(root: ET.Element, default_title: str, limit: int) -> tuple[str, list[FeedEntry]]:
    feed_title = default_title
    entries: list[FeedEntry] = []
    channel = root.find("channel")
    if channel is None:
        return feed_title, entries

    title_el = channel.find("title")
    if title_el is not None and title_el.text:
        feed_title = title_el.text.strip()

    for item in channel.findall("item")[:limit]:
        item_title = (item.findtext("title") or "Untitled").strip()
        item_link = (item.findtext("link") or "").strip()
        content_encoded = ""
        for child in item:
            if _local_xml_name(child.tag) == "encoded" and child.text:
                content_encoded = child.text
                break
        description = item.findtext("description") or ""
        entries.append(FeedEntry(title=item_title, link=item_link, body_html=content_encoded or description))

    return feed_title, entries


def _parse_atom_feed(root: ET.Element, default_title: str, limit: int) -> tuple[str, list[FeedEntry]]:
    feed_title = default_title
    entries: list[FeedEntry] = []

    for child in root:
        lname = _local_xml_name(child.tag)
        if lname == "title" and child.text:
            feed_title = child.text.strip()
        elif lname == "entry" and len(entries) < limit:
            item_title = "Untitled"
            item_link = ""
            content_html = ""
            summary_html = ""
            for sub in child:
                sub_name = _local_xml_name(sub.tag)
                if sub_name == "title" and sub.text:
                    item_title = sub.text.strip()
                elif sub_name == "link" and sub.attrib.get("href"):
                    if sub.attrib.get("rel", "alternate") == "alternate" or not item_link:
                        item_link = sub.attrib["href"]
                elif sub_name == "content" and sub.text:
                    content_html = sub.text
                elif sub_name == "summary" and sub.text:
                    summary_html = sub.text
            entries.append(FeedEntry(title=item_title, link=item_link, body_html=content_html or summary_html))

    return feed_title, entries


def parse_feed_xml(raw_bytes: bytes, default_title: str, limit: int) -> tuple[str, list[FeedEntry]]:
    """Parse RSS 2.0 or Atom XML bytes into (feed_title, entries)."""
    root = ET.fromstring(raw_bytes)
    root_name = _local_xml_name(root.tag)
    if root_name == "rss" or root.find("channel") is not None:
        return _parse_rss_feed(root, default_title, limit)
    return _parse_atom_feed(root, default_title, limit)


def extract_chapters_from_feed(
    feed_url: str,
    entries: list[FeedEntry],
    images: ImageCollector,
    no_images: bool,
    fetch_full: bool,
) -> list[Chapter]:
    """Convert feed entries into Chapters, fetching full article pages when requested or needed."""
    chapters: list[Chapter] = []
    for entry in entries:
        should_fetch_full = (fetch_full or len(entry.body_html.strip()) < FEED_SHORT_BODY_THRESHOLD) and is_http_url(
            entry.link
        )
        if should_fetch_full:
            try:
                chapter = extract_chapter_from_source(entry.link, images, no_images)
                chapter.title = entry.title or chapter.title
                chapters.append(chapter)
                continue
            except Exception as exc:
                print(f"[warn] Full fetch failed for {entry.link}, using feed body: {exc}", file=sys.stderr)

        body_xhtml = html_to_xhtml_body(entry.body_html, entry.link or feed_url, images, no_images)
        chapters.append(Chapter(title=entry.title, body_xhtml=body_xhtml, source=entry.link))

    return chapters
