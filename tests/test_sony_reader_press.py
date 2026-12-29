"""Offline unit and integration tests for sony-reader-press."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from sony_reader_press.cli import main
from sony_reader_press.constants import CHAPTER_SPLIT_THRESHOLD_BYTES, PRS650_HEIGHT, PRS650_WIDTH
from sony_reader_press.images import generate_cover_png, optimize_epub_image, quantize_16_gray
from sony_reader_press.inspect import inspect_epub, inspect_pdf
from sony_reader_press.models import Chapter
from sony_reader_press.sources import parse_feed_xml
from sony_reader_press.text import clean_xml_text, detect_language, is_http_url
from sony_reader_press.xhtml import html_to_xhtml_body, split_chapter_if_needed


def test_text_utilities() -> None:
    assert clean_xml_text("ok\x00\x07text\n") == "oktext\n"
    assert detect_language("こんにちは世界") == "ja"
    assert detect_language("Hello world") == "en"
    assert is_http_url("https://example.com/post") is True
    assert is_http_url("ftp://example.com/file") is False
    assert is_http_url("/local/file.md") is False


def test_image_optimization_and_cover() -> None:
    src = Image.new("RGBA", (1200, 1600), (200, 100, 50, 255))
    buf = io.BytesIO()
    src.save(buf, format="PNG")

    optimized = optimize_epub_image(buf.getvalue())
    assert optimized.ext == "png"
    assert optimized.media_type == "image/png"
    assert optimized.width <= 560
    assert optimized.height <= 720

    with Image.open(io.BytesIO(optimized.data)) as out_im:
        assert out_im.mode == "L"
        assert all(p % 17 == 0 for p in out_im.getdata())

    gray_sample = quantize_16_gray(Image.new("RGB", (4, 4), (100, 120, 140)))
    assert gray_sample.mode == "L"
    assert all(p % 17 == 0 for p in gray_sample.getdata())

    cover_bytes = generate_cover_png("テストタイトル", "Author")
    with Image.open(io.BytesIO(cover_bytes)) as cover_im:
        assert cover_im.size == (PRS650_WIDTH, PRS650_HEIGHT)
        assert cover_im.mode == "L"


def test_html_to_xhtml_and_chapter_splitting() -> None:
    raw_html = (
        '<article><script>alert(1)</script><p>Hello &amp; <strong>World</strong></p>'
        '<a href="https://example.com"></a><a href="https://example.com">Link</a></article>'
    )
    xhtml_body = html_to_xhtml_body(raw_html, base=None, images=None, no_images=True)
    assert "<script" not in xhtml_body
    assert "<article" not in xhtml_body
    assert "<div>" in xhtml_body
    assert "<strong>World</strong>" in xhtml_body
    assert '<a href="https://example.com">Link</a>' in xhtml_body
    assert xhtml_body.count("<a ") == 1

    # Oversized chapter should split below CHAPTER_SPLIT_THRESHOLD_BYTES
    paragraph = "<p>" + ("A" * 2000) + "</p>"
    huge_body = "\n".join(paragraph for _ in range(120))
    parts = split_chapter_if_needed(Chapter(title="Big", body_xhtml=huge_body), lang="en")
    assert len(parts) >= 2
    for part_title, doc_xhtml in parts:
        assert part_title.startswith("Big (")
        assert len(doc_xhtml.encode("utf-8")) <= CHAPTER_SPLIT_THRESHOLD_BYTES


def test_parse_rss_and_atom_feeds() -> None:
    rss_xml = b"""<?xml version="1.0" encoding="utf-8"?>
    <rss version="2.0">
      <channel>
        <title>My RSS</title>
        <item><title>Post 1</title><link>https://example.com/1</link><description>Body 1</description></item>
        <item><title>Post 2</title><link>https://example.com/2</link><description>Body 2</description></item>
      </channel>
    </rss>"""
    title, entries = parse_feed_xml(rss_xml, "Default", limit=1)
    assert title == "My RSS"
    assert len(entries) == 1
    assert entries[0].title == "Post 1"

    atom_xml = b"""<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>My Atom</title>
      <entry>
        <title>Entry 1</title>
        <link rel="alternate" href="https://example.com/a1" />
        <content>Atom body</content>
      </entry>
    </feed>"""
    atom_title, atom_entries = parse_feed_xml(atom_xml, "Default", limit=5)
    assert atom_title == "My Atom"
    assert len(atom_entries) == 1
    assert atom_entries[0].link == "https://example.com/a1"


def test_cli_web_and_inspect_e2e(tmp_path: Path) -> None:
    md_file = tmp_path / "sample.md"
    md_file.write_text("# Sample Chapter\n\nHello Sony Reader!\n", encoding="utf-8")
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("First paragraph.\n\nSecond paragraph.", encoding="utf-8")
    out_epub = tmp_path / "book.epub"

    rc = main(["web", str(md_file), str(txt_file), "--title", "Test Book", "-o", str(out_epub)])
    assert rc == 0
    assert out_epub.is_file()

    with zipfile.ZipFile(out_epub, "r") as zf:
        assert zf.namelist()[0] == "mimetype"

    report = inspect_epub(out_epub)
    assert report.status == "PASS"
    assert report.exit_code == 0
    assert main(["inspect", str(out_epub)]) == 0


def test_cli_pdf_modes_and_inspect_e2e(tmp_path: Path) -> None:
    src_pdf = tmp_path / "input.pdf"
    page_img = Image.new("L", (800, 1100), color=255)
    draw = ImageDraw.Draw(page_img)
    draw.rectangle([100, 120, 700, 950], outline=0, width=4)
    draw.text((150, 200), "Sony Reader PDF Test", fill=0)
    page_img.save(str(src_pdf), format="PDF")

    raster_pdf = tmp_path / "raster.pdf"
    vector_pdf = tmp_path / "vector.pdf"
    epub_from_pdf = tmp_path / "from_pdf.epub"

    assert main(["pdf", str(src_pdf), "-o", str(raster_pdf), "--mode", "raster", "--dpi", "100"]) == 0
    assert inspect_pdf(raster_pdf).status == "PASS"
    assert main(["inspect", str(raster_pdf)]) == 0

    assert main(["pdf", str(src_pdf), "-o", str(vector_pdf), "--mode", "vector"]) == 0
    assert inspect_pdf(vector_pdf).status == "PASS"

    assert main(["pdf", str(src_pdf), "-o", str(epub_from_pdf), "--mode", "epub"]) == 0
    assert inspect_epub(epub_from_pdf).status == "PASS"
