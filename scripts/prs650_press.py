#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "httpx>=0.27",
#   "beautifulsoup4>=4.12",
#   "lxml>=5.0",
#   "lxml-html-clean>=0.2",
#   "readability-lxml>=0.8.1",
#   "markdown>=3.6",
#   "pillow>=10.0",
#   "pymupdf>=1.24",
# ]
# ///
"""prs650-press: Convert blogs, websites, feeds, docs, and PDFs for Sony Reader PRS-650."""

from __future__ import annotations

import argparse
import html
import io
import os
import re
import statistics
import sys
import uuid
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse

import pymupdf as fitz
import httpx
import markdown as md_lib
from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps
from readability import Document

PRS650_W = 600
PRS650_H = 800
EPUB_IMG_MAX_W = 560
EPUB_IMG_MAX_H = 720
MAX_CHAPTER_BYTES = 180 * 1024
RMSDK_HARD_LIMIT_BYTES = 260 * 1024

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)

INVALID_XML_RE = re.compile(r"[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD]")
JAPANESE_CHAR_RE = re.compile(r"[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]")

STRIP_TAGS = {
    "script",
    "style",
    "iframe",
    "form",
    "svg",
    "noscript",
    "button",
    "input",
    "select",
    "textarea",
    "video",
    "audio",
    "canvas",
    "object",
    "embed",
    "source",
    "track",
    "map",
    "area",
}

DIV_REPLACE_TAGS = {
    "article",
    "section",
    "main",
    "header",
    "footer",
    "aside",
    "figure",
    "figcaption",
    "nav",
    "details",
    "summary",
    "address",
    "hgroup",
    "search",
}

VOID_TAGS = {"br", "hr", "img"}

ALLOWED_TAGS = {
    "div",
    "p",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "ul",
    "ol",
    "li",
    "dl",
    "dt",
    "dd",
    "blockquote",
    "pre",
    "code",
    "em",
    "strong",
    "b",
    "i",
    "u",
    "s",
    "del",
    "sub",
    "sup",
    "small",
    "span",
    "a",
    "img",
    "br",
    "hr",
    "table",
    "thead",
    "tbody",
    "tfoot",
    "tr",
    "th",
    "td",
    "caption",
}

SYSTEM_CJK_FONTS = [
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/NotoSansJP-Regular.otf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
]


@dataclass
class ImageAsset:
    filename: str
    media_type: str
    data: bytes
    width: int
    height: int


@dataclass
class Chapter:
    title: str
    body_xhtml: str
    source: str = ""


@dataclass
class EpubBuildOptions:
    title: str
    author: str = "Unknown"
    lang: str = "auto"
    embed_font: Path | None = None
    no_images: bool = False
    no_cover: bool = False
    source_url: str = ""


def clean_xml_text(text: str) -> str:
    """Remove characters illegal in XML 1.0."""
    return INVALID_XML_RE.sub("", text)


def detect_language(text: str) -> str:
    """Detect whether text is primarily Japanese or English."""
    return "ja" if JAPANESE_CHAR_RE.search(text) else "en"


def is_http_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def fetch_bytes(url: str) -> tuple[bytes, str]:
    """Fetch URL content and return (bytes, content_type)."""
    with httpx.Client(
        follow_redirects=True,
        timeout=30.0,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.content, resp.headers.get("content-type", "")


def quantize_16_gray(img: Image.Image) -> Image.Image:
    """Convert image to 16-level grayscale for E Ink Pearl."""
    gray = img.convert("L")
    return gray.point(lambda p: (p // 17) * 17)


def optimize_epub_image(raw: bytes) -> tuple[bytes, str, str, int, int]:
    """Resize and convert an image to 16-level grayscale PNG/JPEG for PRS-650."""
    with Image.open(io.BytesIO(raw)) as im:
        if im.mode in ("RGBA", "LA", "P"):
            rgba = im.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[3])
            gray = bg.convert("L")
        else:
            gray = im.convert("L")

        if gray.width > EPUB_IMG_MAX_W or gray.height > EPUB_IMG_MAX_H:
            gray.thumbnail((EPUB_IMG_MAX_W, EPUB_IMG_MAX_H), Image.Resampling.LANCZOS)

        gray = ImageEnhance.Contrast(gray).enhance(1.1)
        gray = quantize_16_gray(gray)
        out = io.BytesIO()
        gray.save(out, format="PNG", optimize=True)
        return out.getvalue(), "png", "image/png", gray.width, gray.height


class ImageCollector:
    """Deduplicates and stores optimized images for an EPUB."""

    def __init__(self) -> None:
        self.assets: list[ImageAsset] = []
        self._by_key: dict[str, str] = {}

    def add_from_ref(self, ref: str, base: str | Path | None) -> str | None:
        ref = ref.strip()
        if not ref or ref.startswith("data:"):
            return None

        resolved: str
        raw: bytes
        try:
            if is_http_url(ref):
                resolved = ref
                if resolved in self._by_key:
                    return self._by_key[resolved]
                raw, _ = fetch_bytes(resolved)
            elif isinstance(base, str) and is_http_url(base):
                resolved = urljoin(base, ref)
                if resolved in self._by_key:
                    return self._by_key[resolved]
                raw, _ = fetch_bytes(resolved)
            else:
                base_dir = base if isinstance(base, Path) else Path(".")
                path = (base_dir / ref).resolve()
                resolved = str(path)
                if resolved in self._by_key:
                    return self._by_key[resolved]
                if not path.is_file():
                    return None
                raw = path.read_bytes()

            data, ext, media_type, w, h = optimize_epub_image(raw)
        except Exception as exc:
            print(f"[warn] Skipping image {ref}: {exc}", file=sys.stderr)
            return None

        idx = len(self.assets) + 1
        filename = f"images/img_{idx:03d}.{ext}"
        self.assets.append(ImageAsset(filename=filename, media_type=media_type, data=data, width=w, height=h))
        self._by_key[resolved] = filename
        return filename

    def add_raw_png(self, png_bytes: bytes, width: int, height: int, name_prefix: str = "pdfimg") -> str:
        idx = len(self.assets) + 1
        filename = f"images/{name_prefix}_{idx:03d}.png"
        self.assets.append(ImageAsset(filename=filename, media_type="image/png", data=png_bytes, width=width, height=height))
        return filename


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
        return html.escape(clean_xml_text(str(node)), quote=False)

    tag_name = node.name.lower() if node.name else ""
    if not tag_name or tag_name in STRIP_TAGS:
        return ""

    if tag_name == "picture":
        img_tag = node.find("img")
        return _serialize_node_to_xhtml(img_tag, base, images, no_images) if img_tag else ""

    if tag_name in DIV_REPLACE_TAGS:
        tag_name = "div"
    elif tag_name not in ALLOWED_TAGS:
        # Unwrap unknown inline/container tags while keeping their children
        return "".join(_serialize_node_to_xhtml(c, base, images, no_images) for c in node.children)

    if tag_name == "img":
        if no_images or images is None:
            return ""
        src = node.get("src") or node.get("data-src") or node.get("data-original") or ""
        if not isinstance(src, str) or not src.strip():
            return ""
        rel_path = images.add_from_ref(src, base)
        if not rel_path:
            return ""
        alt = clean_xml_text(str(node.get("alt") or ""))
        return f'<img src="{html.escape(rel_path, quote=True)}" alt="{html.escape(alt, quote=True)}" />'

    if tag_name in VOID_TAGS:
        return f"<{tag_name} />"

    attrs: list[str] = []
    if tag_name == "a":
        href = node.get("href")
        if isinstance(href, str):
            href = href.strip()
            if href.startswith(("http://", "https://", "mailto:", "#")):
                attrs.append(f'href="{html.escape(clean_xml_text(href), quote=True)}"')
    elif tag_name in ("td", "th"):
        for span_attr in ("colspan", "rowspan"):
            val = node.get(span_attr)
            if isinstance(val, str) and val.isdigit():
                attrs.append(f'{span_attr}="{val}"')

    attr_str = (" " + " ".join(attrs)) if attrs else ""
    inner = "".join(_serialize_node_to_xhtml(c, base, images, no_images) for c in node.children)

    # Drop empty anchors or empty divs with nothing inside
    if tag_name == "a" and not inner.strip():
        return ""
    return f"<{tag_name}{attr_str}>{inner}</{tag_name}>"


def html_to_xhtml_body(
    raw_html: str,
    base: str | Path | None,
    images: ImageCollector | None,
    no_images: bool,
) -> str:
    """Convert arbitrary HTML fragment or document into clean XHTML 1.1 body content."""
    soup = BeautifulSoup(raw_html, "lxml")
    root = soup.body if soup.body else soup
    parts = [_serialize_node_to_xhtml(c, base, images, no_images) for c in root.children]
    joined = "\n".join(p for p in parts if p.strip())
    return joined if joined.strip() else "<p>(No extractable content)</p>"


def wrap_xhtml_document(title: str, body_xhtml: str, lang: str) -> str:
    """Wrap XHTML body fragment in a strict XHTML 1.1 document."""
    safe_title = html.escape(clean_xml_text(title), quote=False)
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
    if len(full_doc.encode("utf-8")) <= MAX_CHAPTER_BYTES:
        return [(chapter.title, full_doc)]

    soup = BeautifulSoup(f"<div>{chapter.body_xhtml}</div>", "xml")
    container = soup.div
    blocks = [str(c) for c in container.children if str(c).strip()] if container else [chapter.body_xhtml]

    chunks: list[list[str]] = []
    current: list[str] = []
    current_bytes = 0
    overhead = 1024

    for block in blocks:
        b_bytes = len(block.encode("utf-8"))
        if current and current_bytes + b_bytes + overhead > MAX_CHAPTER_BYTES:
            chunks.append(current)
            current = [block]
            current_bytes = b_bytes
        else:
            current.append(block)
            current_bytes += b_bytes

    if current:
        chunks.append(current)

    results: list[tuple[str, str]] = []
    total = len(chunks)
    for i, chunk in enumerate(chunks, start=1):
        part_title = f"{chapter.title} ({i}/{total})" if total > 1 else chapter.title
        doc = wrap_xhtml_document(part_title, "\n".join(chunk), lang)
        results.append((part_title, doc))
    return results


def _load_cover_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path_str in SYSTEM_CJK_FONTS:
        p = Path(path_str)
        if p.is_file():
            try:
                return ImageFont.truetype(str(p), size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_text_for_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for ch in text:
        if ch == "\n":
            lines.append(current)
            current = ""
            continue
        candidate = current + ch
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) > max_w and current:
            lines.append(current)
            current = ch
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def generate_cover_png(title: str, author: str) -> bytes:
    """Generate a crisp 600x800 16-level grayscale cover image for PRS-650."""
    img = Image.new("L", (PRS650_W, PRS650_H), color=255)
    draw = ImageDraw.Draw(img)

    # Minimalist double frame
    draw.rectangle([28, 28, PRS650_W - 28, PRS650_H - 28], outline=0, width=3)
    draw.rectangle([38, 38, PRS650_W - 38, PRS650_H - 38], outline=128, width=1)

    title_font = _load_cover_font(36)
    author_font = _load_cover_font(22)
    footer_font = _load_cover_font(16)

    max_text_w = PRS650_W - 120
    title_lines = _wrap_text_for_width(draw, title, title_font, max_text_w)[:8]

    y = 180
    for line in title_lines:
        draw.text((60, y), line, fill=0, font=title_font)
        bbox = draw.textbbox((0, 0), line, font=title_font)
        y += (bbox[3] - bbox[1]) + 16

    draw.line([(60, y + 24), (PRS650_W - 60, y + 24)], fill=64, width=2)

    if author:
        author_lines = _wrap_text_for_width(draw, author, author_font, max_text_w)[:3]
        ay = y + 52
        for line in author_lines:
            draw.text((60, ay), line, fill=32, font=author_font)
            bbox = draw.textbbox((0, 0), line, font=author_font)
            ay += (bbox[3] - bbox[1]) + 10

    draw.text((60, PRS650_H - 80), "Sony Reader PRS-650 Edition", fill=96, font=footer_font)

    img = quantize_16_gray(img)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def build_css(font_filename: str | None) -> str:
    """Build EPUB 2 / Adobe RMSDK compatible CSS."""
    font_face = ""
    font_family_rule = ""
    if font_filename:
        font_face = (
            "@font-face {\n"
            '  font-family: "CustomPRSFont";\n'
            f'  src: url("fonts/{font_filename}");\n'
            "}\n\n"
        )
        font_family_rule = '  font-family: "CustomPRSFont", serif;\n'

    return (
        f"{font_face}"
        "body {\n"
        "  color: #000000;\n"
        "  background-color: #ffffff;\n"
        "  line-height: 1.6;\n"
        "  margin: 0.8em;\n"
        f"{font_family_rule}"
        "}\n"
        "h1, h2, h3, h4 {\n"
        "  line-height: 1.3;\n"
        "  margin-top: 1.1em;\n"
        "  margin-bottom: 0.4em;\n"
        "  page-break-after: avoid;\n"
        "}\n"
        "h1 { font-size: 1.35em; border-bottom: 1px solid #888888; padding-bottom: 0.2em; }\n"
        "h2 { font-size: 1.2em; }\n"
        "h3 { font-size: 1.05em; }\n"
        "p { margin-top: 0; margin-bottom: 0.7em; }\n"
        "blockquote {\n"
        "  margin: 0.8em 0;\n"
        "  padding-left: 0.8em;\n"
        "  border-left: 3px solid #666666;\n"
        "  color: #222222;\n"
        "}\n"
        "pre {\n"
        "  white-space: pre-wrap;\n"
        "  word-wrap: break-word;\n"
        "  font-family: monospace;\n"
        "  font-size: 0.85em;\n"
        "  background-color: #f4f4f4;\n"
        "  padding: 0.5em;\n"
        "  border: 1px solid #cccccc;\n"
        "}\n"
        "code { font-family: monospace; font-size: 0.9em; }\n"
        "img { max-width: 100%; height: auto; display: block; margin: 0.6em auto; }\n"
        "table { border-collapse: collapse; width: 100%; margin: 0.8em 0; font-size: 0.9em; }\n"
        "th, td { border: 1px solid #666666; padding: 0.3em 0.4em; text-align: left; }\n"
        "th { background-color: #eeeeee; }\n"
        "a { color: #000000; text-decoration: underline; }\n"
    )


def build_epub2(
    chapters: list[Chapter],
    images: ImageCollector,
    options: EpubBuildOptions,
    output_path: Path,
) -> None:
    """Package chapters and assets into a strict EPUB 2.0.1 archive."""
    sample_text = options.title + " " + " ".join(c.body_xhtml[:1000] for c in chapters[:3])
    lang = detect_language(sample_text) if options.lang == "auto" else options.lang

    expanded_chapters: list[tuple[str, str, str]] = []
    idx = 1
    for ch in chapters:
        for part_title, doc_xhtml in split_chapter_if_needed(ch, lang):
            fname = f"ch_{idx:03d}.xhtml"
            expanded_chapters.append((fname, part_title, doc_xhtml))
            idx += 1

    book_uuid = f"urn:uuid:{uuid.uuid4()}"
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    font_filename: str | None = None
    font_bytes: bytes | None = None
    font_media = "application/vnd.ms-opentype"
    if options.embed_font:
        if not options.embed_font.is_file():
            raise FileNotFoundError(f"Font not found: {options.embed_font}")
        font_filename = options.embed_font.name
        font_bytes = options.embed_font.read_bytes()
        if font_filename.lower().endswith(".ttf"):
            font_media = "application/x-font-truetype"

    cover_bytes: bytes | None = None
    if not options.no_cover:
        cover_bytes = generate_cover_png(options.title, options.author)

    manifest_items: list[str] = [
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml" />',
        '<item id="css" href="style.css" media-type="text/css" />',
    ]
    spine_items: list[str] = []

    if cover_bytes is not None:
        manifest_items.append('<item id="cover-image" href="images/cover.png" media-type="image/png" />')
        manifest_items.append('<item id="cover" href="cover.xhtml" media-type="application/xhtml+xml" />')
        spine_items.append('<itemref idref="cover" linear="no" />')

    if font_filename:
        manifest_items.append(
            f'<item id="embedded-font" href="fonts/{html.escape(font_filename, quote=True)}" media-type="{font_media}" />'
        )

    for i, asset in enumerate(images.assets, start=1):
        manifest_items.append(
            f'<item id="img_{i:03d}" href="{html.escape(asset.filename, quote=True)}" media-type="{asset.media_type}" />'
        )

    for i, (fname, _, _) in enumerate(expanded_chapters, start=1):
        item_id = f"ch_{i:03d}"
        manifest_items.append(f'<item id="{item_id}" href="{fname}" media-type="application/xhtml+xml" />')
        spine_items.append(f'<itemref idref="{item_id}" />')

    safe_title = html.escape(clean_xml_text(options.title), quote=False)
    safe_author = html.escape(clean_xml_text(options.author), quote=False)
    cover_meta = '<meta name="cover" content="cover-image" />' if cover_bytes is not None else ""
    source_meta = (
        f"<dc:source>{html.escape(clean_xml_text(options.source_url), quote=False)}</dc:source>"
        if options.source_url
        else ""
    )
    guide_xml = (
        "<guide>\n"
        '  <reference type="cover" title="Cover" href="cover.xhtml" />\n'
        "</guide>\n"
        if cover_bytes is not None
        else ""
    )

    content_opf = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="BookId" version="2.0">\n'
        '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">\n'
        f"    <dc:title>{safe_title}</dc:title>\n"
        f'    <dc:creator opf:role="aut">{safe_author}</dc:creator>\n'
        f"    <dc:language>{lang}</dc:language>\n"
        f'    <dc:identifier id="BookId" opf:scheme="UUID">{book_uuid}</dc:identifier>\n'
        f"    <dc:date>{now_iso}</dc:date>\n"
        f"    {source_meta}\n"
        f"    {cover_meta}\n"
        "  </metadata>\n"
        "  <manifest>\n    "
        + "\n    ".join(manifest_items)
        + "\n  </manifest>\n"
        '  <spine toc="ncx">\n    '
        + "\n    ".join(spine_items)
        + "\n  </spine>\n"
        f"  {guide_xml}"
        "</package>\n"
    )

    nav_points: list[str] = []
    for i, (fname, part_title, _) in enumerate(expanded_chapters, start=1):
        safe_part = html.escape(clean_xml_text(part_title), quote=False)
        nav_points.append(
            f'    <navPoint id="navPoint-{i}" playOrder="{i}">\n'
            f"      <navLabel><text>{safe_part}</text></navLabel>\n"
            f'      <content src="{fname}" />\n'
            "    </navPoint>"
        )

    toc_ncx = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!DOCTYPE ncx PUBLIC "-//NISO//DTD ncx 2005-1//EN" '
        '"http://www.daisy.org/z3986/2005/ncx-2005-1.dtd">\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
        "  <head>\n"
        f'    <meta name="dtb:uid" content="{book_uuid}" />\n'
        '    <meta name="dtb:depth" content="1" />\n'
        '    <meta name="dtb:totalPageCount" content="0" />\n'
        '    <meta name="dtb:maxPageNumber" content="0" />\n'
        "  </head>\n"
        f"  <docTitle><text>{safe_title}</text></docTitle>\n"
        "  <navMap>\n"
        + "\n".join(nav_points)
        + "\n  </navMap>\n"
        "</ncx>\n"
    )

    container_xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        "  <rootfiles>\n"
        '    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml" />\n'
        "  </rootfiles>\n"
        "</container>\n"
    )

    cover_xhtml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
        '"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{lang}">\n'
        "<head><title>Cover</title></head>\n"
        '<body style="margin:0;padding:0;text-align:center;">\n'
        '  <div><img src="images/cover.png" alt="Cover" style="max-width:100%;max-height:100%;" /></div>\n'
        "</body>\n</html>\n"
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w") as zf:
        zf.writestr("mimetype", b"application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", content_opf.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/toc.ncx", toc_ncx.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/style.css", build_css(font_filename).encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)

        if cover_bytes is not None:
            zf.writestr("OEBPS/images/cover.png", cover_bytes, compress_type=zipfile.ZIP_DEFLATED)
            zf.writestr("OEBPS/cover.xhtml", cover_xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)

        if font_filename and font_bytes is not None:
            zf.writestr(f"OEBPS/fonts/{font_filename}", font_bytes, compress_type=zipfile.ZIP_DEFLATED)

        for asset in images.assets:
            zf.writestr(f"OEBPS/{asset.filename}", asset.data, compress_type=zipfile.ZIP_DEFLATED)

        for fname, _, doc_xhtml in expanded_chapters:
            zf.writestr(f"OEBPS/{fname}", doc_xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)


def extract_chapter_from_source(
    src: str,
    images: ImageCollector,
    no_images: bool,
) -> Chapter:
    """Load a URL or local file (.md, .html, .txt) into a Chapter."""
    if is_http_url(src):
        raw_bytes, _ = fetch_bytes(src)
        raw_html = raw_bytes.decode("utf-8", errors="replace")
        doc = Document(raw_html)
        title = clean_xml_text(doc.short_title() or urlparse(src).netloc)
        summary_html = doc.summary(html_partial=True)
        body_xhtml = html_to_xhtml_body(summary_html, src, images, no_images)
        return Chapter(title=title, body_xhtml=body_xhtml, source=src)

    path = Path(src).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {src}")

    text = path.read_text(encoding="utf-8", errors="replace")
    suffix = path.suffix.lower()

    if suffix in (".md", ".markdown"):
        title = path.stem
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("# "):
                title = stripped[2:].strip()
                break
        rendered = md_lib.markdown(text, extensions=["fenced_code", "tables", "toc"])
        body_xhtml = html_to_xhtml_body(rendered, path.parent, images, no_images)
        return Chapter(title=title, body_xhtml=body_xhtml, source=str(path))

    if suffix in (".html", ".htm"):
        soup = BeautifulSoup(text, "lxml")
        title = soup.title.string.strip() if soup.title and soup.title.string else path.stem
        if soup.find("nav") or soup.find("article") or len(text) > 8000:
            doc = Document(text)
            title = clean_xml_text(doc.short_title() or title)
            fragment = doc.summary(html_partial=True)
        else:
            fragment = text
        body_xhtml = html_to_xhtml_body(fragment, path.parent, images, no_images)
        return Chapter(title=title, body_xhtml=body_xhtml, source=str(path))

    # Plain text fallback
    paragraphs = [f"<p>{html.escape(clean_xml_text(p.strip()))}</p>" for p in re.split(r"\n\s*\n", text) if p.strip()]
    body_xhtml = "\n".join(paragraphs) if paragraphs else "<p>(Empty file)</p>"
    return Chapter(title=path.stem, body_xhtml=body_xhtml, source=str(path))


def cmd_web(args: argparse.Namespace) -> int:
    images = ImageCollector()
    chapters = [extract_chapter_from_source(inp, images, args.no_images) for inp in args.inputs]

    title = args.title or (chapters[0].title if len(chapters) == 1 else "Web Collection")
    author = args.author or (urlparse(args.inputs[0]).netloc if is_http_url(args.inputs[0]) else "prs650-press")
    source_url = args.inputs[0] if len(args.inputs) == 1 and is_http_url(args.inputs[0]) else ""

    out_path = Path(args.output)
    build_epub2(
        chapters=chapters,
        images=images,
        options=EpubBuildOptions(
            title=title,
            author=author,
            lang=args.lang,
            embed_font=Path(args.embed_font) if args.embed_font else None,
            no_images=args.no_images,
            no_cover=args.no_cover,
            source_url=source_url,
        ),
        output_path=out_path,
    )
    print(f"Created EPUB 2.0.1: {out_path} ({out_path.stat().st_size:,} bytes, {len(chapters)} chapter(s))")
    return 0


def _local_name(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def cmd_feed(args: argparse.Namespace) -> int:
    raw_bytes, _ = fetch_bytes(args.feed_url)
    root = ET.fromstring(raw_bytes)
    root_name = _local_name(root.tag)

    feed_title = args.title or "RSS Feed"
    entries: list[tuple[str, str, str]] = []  # (title, link, html_content)

    if root_name == "rss" or root.find("channel") is not None:
        channel = root.find("channel")
        if channel is not None:
            t_el = channel.find("title")
            if not args.title and t_el is not None and t_el.text:
                feed_title = t_el.text.strip()
            for item in channel.findall("item")[: args.limit]:
                item_title = (item.findtext("title") or "Untitled").strip()
                item_link = (item.findtext("link") or "").strip()
                content_encoded = ""
                for child in item:
                    if _local_name(child.tag) == "encoded" and child.text:
                        content_encoded = child.text
                        break
                desc = item.findtext("description") or ""
                entries.append((item_title, item_link, content_encoded or desc))
    else:
        # Atom
        for child in root:
            lname = _local_name(child.tag)
            if lname == "title" and not args.title and child.text:
                feed_title = child.text.strip()
            elif lname == "entry" and len(entries) < args.limit:
                item_title = "Untitled"
                item_link = ""
                content_html = ""
                summary_html = ""
                for sub in child:
                    sl = _local_name(sub.tag)
                    if sl == "title" and sub.text:
                        item_title = sub.text.strip()
                    elif sl == "link" and sub.attrib.get("href"):
                        if sub.attrib.get("rel", "alternate") == "alternate" or not item_link:
                            item_link = sub.attrib["href"]
                    elif sl == "content" and sub.text:
                        content_html = sub.text
                    elif sl == "summary" and sub.text:
                        summary_html = sub.text
                entries.append((item_title, item_link, content_html or summary_html))

    if not entries:
        raise ValueError(f"No entries found in feed: {args.feed_url}")

    images = ImageCollector()
    chapters: list[Chapter] = []
    for item_title, item_link, item_html in entries:
        if (args.fetch_full or len(item_html.strip()) < 400) and is_http_url(item_link):
            try:
                ch = extract_chapter_from_source(item_link, images, args.no_images)
                ch.title = item_title or ch.title
                chapters.append(ch)
                continue
            except Exception as exc:
                print(f"[warn] Full fetch failed for {item_link}, using feed body: {exc}", file=sys.stderr)
        body_xhtml = html_to_xhtml_body(item_html, item_link or args.feed_url, images, args.no_images)
        chapters.append(Chapter(title=item_title, body_xhtml=body_xhtml, source=item_link))

    out_path = Path(args.output)
    build_epub2(
        chapters=chapters,
        images=images,
        options=EpubBuildOptions(
            title=feed_title,
            author=args.author or urlparse(args.feed_url).netloc,
            lang=args.lang,
            embed_font=Path(args.embed_font) if args.embed_font else None,
            no_images=args.no_images,
            no_cover=args.no_cover,
            source_url=args.feed_url,
        ),
        output_path=out_path,
    )
    print(f"Created EPUB 2.0.1 from feed: {out_path} ({len(chapters)} entries)")
    return 0


def _find_ink_bbox(gray_img: Image.Image, white_threshold: int = 245) -> tuple[int, int, int, int] | None:
    """Find non-white content bounding box, ignoring sparse 1-2px scan noise."""
    bw = gray_img.point(lambda p: 255 if p < white_threshold else 0)
    bbox = bw.getbbox()
    return bbox


def _crop_with_margin(img: Image.Image, bbox: tuple[int, int, int, int] | None, margin_frac: float) -> Image.Image:
    if not bbox:
        return img
    x0, y0, x1, y1 = bbox
    pad_x = int(img.width * margin_frac)
    pad_y = int(img.height * margin_frac)
    return img.crop((max(0, x0 - pad_x), max(0, y0 - pad_y), min(img.width, x1 + pad_x), min(img.height, y1 + pad_y)))


def _split_regions(img: Image.Image, split_mode: str) -> list[Image.Image]:
    if split_mode == "none":
        return [img]
    w, h = img.size
    overlap_y = int(h * 0.05)
    if split_mode == "vertical":
        mid = h // 2
        return [
            img.crop((0, 0, w, min(h, mid + overlap_y))),
            img.crop((0, max(0, mid - overlap_y), w, h)),
        ]
    if split_mode == "2col":
        mid_x = w // 2
        overlap_x = int(w * 0.02)
        left = img.crop((0, 0, min(w, mid_x + overlap_x), h))
        right = img.crop((max(0, mid_x - overlap_x), 0, w, h))
        regions: list[Image.Image] = []
        for col in (left, right):
            if col.height > col.width * 1.45:
                mid_y = col.height // 2
                oy = int(col.height * 0.05)
                regions.append(col.crop((0, 0, col.width, min(col.height, mid_y + oy))))
                regions.append(col.crop((0, max(0, mid_y - oy), col.width, col.height)))
            else:
                regions.append(col)
        return regions
    return [img]


def _fit_to_prs650_canvas(img: Image.Image, target_w: int, target_h: int, gamma: float, contrast: float) -> Image.Image:
    if gamma != 1.0:
        inv_g = 1.0 / gamma
        img = img.point(lambda p: int(((p / 255.0) ** inv_g) * 255))
    if contrast != 1.0:
        img = ImageEnhance.Contrast(img).enhance(contrast)

    fitted = ImageOps.contain(img, (target_w, target_h), method=Image.Resampling.LANCZOS)
    fitted = quantize_16_gray(fitted)
    canvas = Image.new("L", (target_w, target_h), color=255)
    offset_x = (target_w - fitted.width) // 2
    offset_y = (target_h - fitted.height) // 2
    canvas.paste(fitted, (offset_x, offset_y))
    return canvas


def _pdf_raster(doc: fitz.Document, out_path: Path, args: argparse.Namespace) -> None:
    target_w, target_h = (PRS650_H, PRS650_W) if args.landscape else (PRS650_W, PRS650_H)
    pt_w = target_w * 72.0 / 167.0
    pt_h = target_h * 72.0 / 167.0

    out_pdf = fitz.open()
    for page in doc:
        pix = page.get_pixmap(dpi=args.dpi, colorspace=fitz.csGRAY, alpha=False)
        img = Image.frombytes("L", [pix.width, pix.height], pix.samples)
        bbox = _find_ink_bbox(img, white_threshold=args.white_threshold)
        cropped = _crop_with_margin(img, bbox, args.margin)
        for region in _split_regions(cropped, args.split):
            final_img = _fit_to_prs650_canvas(region, target_w, target_h, args.gamma, args.contrast)
            buf = io.BytesIO()
            final_img.save(buf, format="PNG", optimize=True)
            new_page = out_pdf.new_page(width=pt_w, height=pt_h)
            new_page.insert_image(fitz.Rect(0, 0, pt_w, pt_h), stream=buf.getvalue())

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_pdf.save(str(out_path), deflate=True, garbage=3)
    out_pdf.close()


def _pdf_vector(doc: fitz.Document, out_path: Path, args: argparse.Namespace) -> None:
    for page in doc:
        pix = page.get_pixmap(dpi=72, colorspace=fitz.csGRAY, alpha=False)
        img = Image.frombytes("L", [pix.width, pix.height], pix.samples)
        bbox = _find_ink_bbox(img, white_threshold=args.white_threshold)
        if not bbox:
            continue
        x0, y0, x1, y1 = bbox
        sx = page.rect.width / pix.width
        sy = page.rect.height / pix.height
        pad_x = page.rect.width * args.margin
        pad_y = page.rect.height * args.margin
        crop_rect = fitz.Rect(
            max(page.rect.x0, page.rect.x0 + x0 * sx - pad_x),
            max(page.rect.y0, page.rect.y0 + y0 * sy - pad_y),
            min(page.rect.x1, page.rect.x0 + x1 * sx + pad_x),
            min(page.rect.y1, page.rect.y0 + y1 * sy + pad_y),
        )
        page.set_cropbox(crop_rect)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path), deflate=True, garbage=3)


def _pdf_to_epub(doc: fitz.Document, out_path: Path, args: argparse.Namespace) -> None:
    font_sizes: list[float] = []
    for page in doc:
        info = page.get_text("dict")
        for block in info.get("blocks", []):
            if block.get("type") == 0:
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        if span.get("text", "").strip():
                            font_sizes.append(float(span.get("size", 10.0)))

    median_size = statistics.median(font_sizes) if font_sizes else 10.5
    images = ImageCollector()
    chapters: list[Chapter] = []

    for p_idx, page in enumerate(doc, start=1):
        html_parts: list[str] = []
        info = page.get_text("dict")
        for block in info.get("blocks", []):
            btype = block.get("type")
            if btype == 0:
                text_buf: list[str] = []
                sizes: list[float] = []
                for line in block.get("lines", []):
                    line_txt = "".join(s.get("text", "") for s in line.get("spans", []))
                    for s in line.get("spans", []):
                        if s.get("text", "").strip():
                            sizes.append(float(s.get("size", median_size)))
                    if line_txt.strip():
                        text_buf.append(line_txt.strip())
                block_text = " ".join(text_buf).strip()
                if not block_text:
                    continue
                avg_size = statistics.mean(sizes) if sizes else median_size
                safe_txt = html.escape(clean_xml_text(block_text))
                if avg_size >= median_size * 1.35:
                    html_parts.append(f"<h2>{safe_txt}</h2>")
                elif avg_size >= median_size * 1.18:
                    html_parts.append(f"<h3>{safe_txt}</h3>")
                else:
                    html_parts.append(f"<p>{safe_txt}</p>")
            elif btype == 1 and not args.no_images and block.get("image"):
                try:
                    data, _, _, w, h = optimize_epub_image(block["image"])
                    fname = images.add_raw_png(data, w, h)
                    html_parts.append(f'<img src="{fname}" alt="Figure" />')
                except Exception:
                    pass

        if html_parts:
            chapters.append(Chapter(title=f"Page {p_idx}", body_xhtml="\n".join(html_parts)))

    if not chapters:
        chapters.append(Chapter(title="Document", body_xhtml="<p>(No extractable text found in PDF; try --mode raster)</p>"))

    title = args.title or (doc.metadata.get("title") or Path(args.input).stem)
    author = args.author or (doc.metadata.get("author") or "prs650-press")
    build_epub2(
        chapters=chapters,
        images=images,
        options=EpubBuildOptions(
            title=title,
            author=author,
            lang=args.lang,
            embed_font=Path(args.embed_font) if args.embed_font else None,
            no_images=args.no_images,
            no_cover=args.no_cover,
        ),
        output_path=out_path,
    )


def cmd_pdf(args: argparse.Namespace) -> int:
    in_path = Path(args.input)
    if not in_path.is_file():
        raise FileNotFoundError(f"PDF not found: {in_path}")
    out_path = Path(args.output)

    with fitz.open(str(in_path)) as doc:
        if args.mode == "raster":
            _pdf_raster(doc, out_path, args)
        elif args.mode == "vector":
            _pdf_vector(doc, out_path, args)
        elif args.mode == "epub":
            _pdf_to_epub(doc, out_path, args)

    print(f"Created {args.mode.upper()} output: {out_path} ({out_path.stat().st_size:,} bytes)")
    return 0


def _inspect_epub(path: Path) -> int:
    errors: list[str] = []
    warnings: list[str] = []
    xhtml_count = 0
    max_xhtml_bytes = 0
    img_count = 0
    max_img_dim = (0, 0)

    with zipfile.ZipFile(path, "r") as zf:
        infos = zf.infolist()
        if not infos:
            print("FAIL: Empty ZIP archive")
            return 1
        if infos[0].filename != "mimetype":
            errors.append(f"First ZIP entry must be 'mimetype', found '{infos[0].filename}'")
        if infos[0].compress_type != zipfile.ZIP_STORED:
            errors.append("mimetype entry must be uncompressed (ZIP_STORED)")
        if zf.read("mimetype") != b"application/epub+zip":
            errors.append("mimetype content must be exactly 'application/epub+zip'")

        names = set(zf.namelist())
        if "META-INF/container.xml" not in names:
            errors.append("Missing META-INF/container.xml")

        opf_paths = [n for n in names if n.endswith(".opf")]
        if not opf_paths:
            errors.append("Missing .opf package file")
        else:
            opf_root = ET.fromstring(zf.read(opf_paths[0]))
            if opf_root.attrib.get("version") != "2.0":
                errors.append(f"OPF version must be '2.0', got '{opf_root.attrib.get('version')}'")

        ncx_paths = [n for n in names if n.endswith(".ncx")]
        if not ncx_paths:
            errors.append("Missing toc.ncx (required for EPUB 2.0.1)")

        for name in sorted(names):
            if name.endswith((".xhtml", ".html")):
                xhtml_count += 1
                raw = zf.read(name)
                max_xhtml_bytes = max(max_xhtml_bytes, len(raw))
                if len(raw) > RMSDK_HARD_LIMIT_BYTES:
                    errors.append(f"{name} is {len(raw):,} bytes (> 260 KB RMSDK limit)")
                try:
                    ET.fromstring(raw)
                except ET.ParseError as exc:
                    errors.append(f"Invalid XML in {name}: {exc}")
            elif name.lower().endswith((".png", ".jpg", ".jpeg", ".gif")):
                img_count += 1
                with Image.open(io.BytesIO(zf.read(name))) as im:
                    max_img_dim = (max(max_img_dim[0], im.width), max(max_img_dim[1], im.height))
                    if im.width > PRS650_W or im.height > PRS650_H:
                        warnings.append(f"Image {name} is {im.width}x{im.height} (> 600x800)")
                    if im.mode not in ("L", "1"):
                        warnings.append(f"Image {name} is mode '{im.mode}' (expected grayscale 'L')")

    status = "FAIL" if errors else ("WARN" if warnings else "PASS")
    print(f"[{status}] EPUB 2.0.1 Inspection: {path}")
    print(f"  Size: {path.stat().st_size:,} bytes | XHTML files: {xhtml_count} (max {max_xhtml_bytes:,} B) | Images: {img_count} (max {max_img_dim[0]}x{max_img_dim[1]})")
    for w in warnings:
        print(f"  WARN: {w}")
    for e in errors:
        print(f"  FAIL: {e}")
    return 1 if errors else 0


def _inspect_pdf(path: Path) -> int:
    warnings: list[str] = []
    with fitz.open(str(path)) as doc:
        pages = len(doc)
        if pages == 0:
            print(f"[FAIL] PDF has 0 pages: {path}")
            return 1
        rect = doc[0].rect
        ratio = rect.width / rect.height if rect.height else 0
        if not (0.68 <= ratio <= 0.82 or 1.22 <= ratio <= 1.45):
            warnings.append(f"Aspect ratio {ratio:.2f} differs from PRS-650 3:4 (0.75) or 4:3 (1.33)")
        file_mb = path.stat().st_size / (1024 * 1024)
        if file_mb > 50:
            warnings.append(f"Large file ({file_mb:.1f} MB) may load slowly on PRS-650")

    status = "WARN" if warnings else "PASS"
    print(f"[{status}] PDF Inspection: {path}")
    print(f"  Pages: {pages} | Size: {path.stat().st_size:,} bytes | First page: {rect.width:.1f}x{rect.height:.1f} pt (ratio {ratio:.2f})")
    for w in warnings:
        print(f"  WARN: {w}")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    path = Path(args.file)
    if not path.is_file():
        print(f"[FAIL] File not found: {path}", file=sys.stderr)
        return 1
    if path.suffix.lower() == ".epub":
        return _inspect_epub(path)
    if path.suffix.lower() == ".pdf":
        return _inspect_pdf(path)
    print(f"[FAIL] Unsupported file type: {path.suffix}", file=sys.stderr)
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="prs650_press", description="Convert web/docs/PDFs for Sony Reader PRS-650.")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_epub_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument("-o", "--output", required=True, help="Output .epub path")
        p.add_argument("--title", default=None, help="Book title")
        p.add_argument("--author", default=None, help="Book author")
        p.add_argument("--lang", default="auto", help="Language code (auto, ja, en)")
        p.add_argument("--embed-font", default=None, help="Path to .ttf or .otf font to embed")
        p.add_argument("--no-images", action="store_true", help="Strip all images")
        p.add_argument("--no-cover", action="store_true", help="Do not generate a cover page")

    p_web = sub.add_parser("web", help="Convert URLs or local MD/HTML/TXT files into EPUB 2.0.1")
    p_web.add_argument("inputs", nargs="+", help="HTTP(S) URLs or local files")
    add_epub_flags(p_web)
    p_web.set_defaults(func=cmd_web)

    p_feed = sub.add_parser("feed", help="Convert an RSS/Atom feed into a multi-chapter EPUB 2.0.1")
    p_feed.add_argument("feed_url", help="RSS or Atom feed URL")
    p_feed.add_argument("--limit", type=int, default=10, help="Max entries to include (default: 10)")
    p_feed.add_argument("--fetch-full", action="store_true", help="Always fetch full article pages")
    add_epub_flags(p_feed)
    p_feed.set_defaults(func=cmd_feed)

    p_pdf = sub.add_parser("pdf", help="Optimize a PDF for PRS-650 (600x800 16-gray, vector crop, or EPUB)")
    p_pdf.add_argument("input", help="Input PDF file")
    p_pdf.add_argument("-o", "--output", required=True, help="Output .pdf or .epub path")
    p_pdf.add_argument("--mode", choices=["raster", "vector", "epub"], default="raster", help="Conversion mode")
    p_pdf.add_argument("--dpi", type=int, default=200, help="Render DPI for raster mode (default: 200)")
    p_pdf.add_argument("--margin", type=float, default=0.02, help="Padding fraction after crop (default: 0.02)")
    p_pdf.add_argument("--white-threshold", type=int, default=245, help="White cutoff 0-255 (default: 245)")
    p_pdf.add_argument("--split", choices=["none", "vertical", "2col"], default="none", help="Page split mode")
    p_pdf.add_argument("--landscape", action="store_true", help="Fit to 800x600 landscape")
    p_pdf.add_argument("--gamma", type=float, default=1.2, help="Gamma boost (default: 1.2)")
    p_pdf.add_argument("--contrast", type=float, default=1.15, help="Contrast boost (default: 1.15)")
    p_pdf.add_argument("--title", default=None, help="EPUB title (epub mode)")
    p_pdf.add_argument("--author", default=None, help="EPUB author (epub mode)")
    p_pdf.add_argument("--lang", default="auto", help="EPUB language (epub mode)")
    p_pdf.add_argument("--embed-font", default=None, help="Font to embed (epub mode)")
    p_pdf.add_argument("--no-images", action="store_true", help="Strip images (epub mode)")
    p_pdf.add_argument("--no-cover", action="store_true", help="Skip cover (epub mode)")
    p_pdf.set_defaults(func=cmd_pdf)

    p_ins = sub.add_parser("inspect", help="Validate an EPUB or PDF for PRS-650 compatibility")
    p_ins.add_argument("file", help="Path to .epub or .pdf")
    p_ins.set_defaults(func=cmd_inspect)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
