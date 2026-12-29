"""HTML-to-XHTML 1.1 sanitization and RMSDK chapter size splitting."""

from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

from sony_reader_press.constants import (
    ALLOWED_TAGS,
    CHAPTER_SPLIT_THRESHOLD_BYTES,
    CHAPTER_WRAPPER_OVERHEAD_BYTES,
    DIV_REPLACE_TAGS,
    STRIP_TAGS,
    VOID_TAGS,
)
from sony_reader_press.images import ImageCollector
from sony_reader_press.models import Chapter
from sony_reader_press.text import escape_xml_attr, escape_xml_text


def _serialize_image_tag(
    node: Tag,
    base: str | Path | None,
    images: ImageCollector | None,
    no_images: bool,
) -> str:
    if no_images or images is None:
        return ""
    src = node.get("src") or node.get("data-src") or node.get("data-original") or ""
    if not isinstance(src, str) or not src.strip():
        return ""
    rel_path = images.add_from_ref(src, base)
    if not rel_path:
        return ""
    alt = str(node.get("alt") or "")
    return f'<img src="{escape_xml_attr(rel_path)}" alt="{escape_xml_attr(alt)}" />'


def _collect_tag_attributes(node: Tag, tag_name: str) -> list[str]:
    attrs: list[str] = []
    if tag_name == "a":
        href = node.get("href")
        if isinstance(href, str):
            cleaned_href = href.strip()
            if cleaned_href.startswith(("http://", "https://", "mailto:", "#")):
                attrs.append(f'href="{escape_xml_attr(cleaned_href)}"')
    elif tag_name in ("td", "th"):
        for span_attr in ("colspan", "rowspan"):
            val = node.get(span_attr)
            if isinstance(val, str) and val.isdigit():
                attrs.append(f'{span_attr}="{val}"')
    return attrs


def _serialize_node_to_xhtml(
    node: Tag | NavigableString,
    base: str | Path | None,
    images: ImageCollector | None,
    no_images: bool,
) -> str:
    """Recursively serialize a BeautifulSoup node into strict XHTML 1.1."""
    if isinstance(node, Comment):
        return ""
    if isinstance(node, NavigableString):
        return escape_xml_text(str(node))

    tag_name = node.name.lower() if node.name else ""
    if not tag_name or tag_name in STRIP_TAGS:
        return ""

    if tag_name == "picture":
        img_tag = node.find("img")
        return _serialize_node_to_xhtml(img_tag, base, images, no_images) if img_tag else ""

    if tag_name in DIV_REPLACE_TAGS:
        tag_name = "div"
    elif tag_name not in ALLOWED_TAGS:
        # Unwrap unknown tags while preserving their children.
        return "".join(_serialize_node_to_xhtml(child, base, images, no_images) for child in node.children)

    if tag_name == "img":
        return _serialize_image_tag(node, base, images, no_images)

    if tag_name in VOID_TAGS:
        return f"<{tag_name} />"

    attrs = _collect_tag_attributes(node, tag_name)
    attr_str = (" " + " ".join(attrs)) if attrs else ""
    inner = "".join(_serialize_node_to_xhtml(child, base, images, no_images) for child in node.children)

    if tag_name == "a" and not inner.strip():
        return ""
    return f"<{tag_name}{attr_str}>{inner}</{tag_name}>"


def html_to_xhtml_body(
    raw_html: str,
    base: str | Path | None,
    images: ImageCollector | None,
    no_images: bool,
) -> str:
    """Convert an arbitrary HTML fragment or document into clean XHTML 1.1 body content."""
    soup = BeautifulSoup(raw_html, "lxml")
    root = soup.body if soup.body else soup
    parts = [_serialize_node_to_xhtml(child, base, images, no_images) for child in root.children]
    joined = "\n".join(part for part in parts if part.strip())
    return joined if joined.strip() else "<p>(No extractable content)</p>"


def wrap_xhtml_document(title: str, body_xhtml: str, lang: str) -> str:
    """Wrap an XHTML body fragment in a strict XHTML 1.1 document."""
    safe_title = escape_xml_text(title)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
        '"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{lang}">\n'
        "<head>\n"
        f"  <title>{safe_title}</title>\n"
        '  <link rel="stylesheet" type="text/css" href="style.css" />\n'
        "</head>\n"
        "<body>\n"
        f"  <h1>{safe_title}</h1>\n"
        f"{body_xhtml}\n"
        "</body>\n"
        "</html>\n"
    )


def split_chapter_if_needed(chapter: Chapter, lang: str) -> list[tuple[str, str]]:
    """Split oversized chapters so every XHTML file stays safely below RMSDK's 260 KB limit."""
    full_doc = wrap_xhtml_document(chapter.title, chapter.body_xhtml, lang)
    if len(full_doc.encode("utf-8")) <= CHAPTER_SPLIT_THRESHOLD_BYTES:
        return [(chapter.title, full_doc)]

    soup = BeautifulSoup(f"<div>{chapter.body_xhtml}</div>", "xml")
    container = soup.div
    blocks = [str(child) for child in container.children if str(child).strip()] if container else [chapter.body_xhtml]

    chunks: list[list[str]] = []
    current_chunk: list[str] = []
    current_bytes = 0

    for block in blocks:
        block_bytes = len(block.encode("utf-8"))
        would_exceed = (
            current_chunk
            and current_bytes + block_bytes + CHAPTER_WRAPPER_OVERHEAD_BYTES > CHAPTER_SPLIT_THRESHOLD_BYTES
        )
        if would_exceed:
            chunks.append(current_chunk)
            current_chunk = [block]
            current_bytes = block_bytes
        else:
            current_chunk.append(block)
            current_bytes += block_bytes

    if current_chunk:
        chunks.append(current_chunk)

    total = len(chunks)
    results: list[tuple[str, str]] = []
    for index, chunk in enumerate(chunks, start=1):
        part_title = f"{chapter.title} ({index}/{total})" if total > 1 else chapter.title
        doc = wrap_xhtml_document(part_title, "\n".join(chunk), lang)
        results.append((part_title, doc))
    return results
