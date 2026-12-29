"""EPUB 2.0.1 packaging compatible with Sony Reader Adobe RMSDK."""

from __future__ import annotations

import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sony_reader_press.images import ImageCollector, generate_cover_png
from sony_reader_press.models import Chapter, EpubBuildOptions, ExpandedChapter
from sony_reader_press.text import detect_language, escape_xml_attr, escape_xml_text
from sony_reader_press.xhtml import split_chapter_if_needed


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


def _expand_chapters(chapters: list[Chapter], lang: str) -> list[ExpandedChapter]:
    expanded: list[ExpandedChapter] = []
    idx = 1
    for chapter in chapters:
        for part_title, doc_xhtml in split_chapter_if_needed(chapter, lang):
            expanded.append(
                ExpandedChapter(
                    filename=f"ch_{idx:03d}.xhtml",
                    title=part_title,
                    xhtml=doc_xhtml,
                )
            )
            idx += 1
    return expanded


def _load_embedded_font(font_path: Path) -> tuple[str, bytes, str]:
    if not font_path.is_file():
        raise FileNotFoundError(f"Font not found: {font_path}")
    font_filename = font_path.name
    font_bytes = font_path.read_bytes()
    media_type = (
        "application/x-font-truetype"
        if font_filename.lower().endswith(".ttf")
        else "application/vnd.ms-opentype"
    )
    return font_filename, font_bytes, media_type


def _build_content_opf(
    options: EpubBuildOptions,
    lang: str,
    book_uuid: str,
    now_iso: str,
    has_cover: bool,
    font_info: tuple[str, str] | None,
    images: ImageCollector,
    expanded_chapters: list[ExpandedChapter],
) -> str:
    manifest_items: list[str] = [
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml" />',
        '<item id="css" href="style.css" media-type="text/css" />',
    ]
    spine_items: list[str] = []

    if has_cover:
        manifest_items.append('<item id="cover-image" href="images/cover.png" media-type="image/png" />')
        manifest_items.append('<item id="cover" href="cover.xhtml" media-type="application/xhtml+xml" />')
        spine_items.append('<itemref idref="cover" linear="no" />')

    if font_info is not None:
        font_filename, font_media = font_info
        manifest_items.append(
            f'<item id="embedded-font" href="fonts/{escape_xml_attr(font_filename)}" media-type="{font_media}" />'
        )

    for idx, asset in enumerate(images.assets, start=1):
        manifest_items.append(
            f'<item id="img_{idx:03d}" href="{escape_xml_attr(asset.filename)}" media-type="{asset.media_type}" />'
        )

    for idx, chapter in enumerate(expanded_chapters, start=1):
        item_id = f"ch_{idx:03d}"
        manifest_items.append(f'<item id="{item_id}" href="{chapter.filename}" media-type="application/xhtml+xml" />')
        spine_items.append(f'<itemref idref="{item_id}" />')

    safe_title = escape_xml_text(options.title)
    safe_author = escape_xml_text(options.author)
    cover_meta = '<meta name="cover" content="cover-image" />' if has_cover else ""
    source_meta = f"<dc:source>{escape_xml_text(options.source_url)}</dc:source>" if options.source_url else ""
    guide_xml = (
        "<guide>\n"
        '  <reference type="cover" title="Cover" href="cover.xhtml" />\n'
        "</guide>\n"
        if has_cover
        else ""
    )

    return (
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


def _build_toc_ncx(
    title: str,
    book_uuid: str,
    expanded_chapters: list[ExpandedChapter],
) -> str:
    nav_points = [
        (
            f'    <navPoint id="navPoint-{idx}" playOrder="{idx}">\n'
            f"      <navLabel><text>{escape_xml_text(chapter.title)}</text></navLabel>\n"
            f'      <content src="{chapter.filename}" />\n'
            "    </navPoint>"
        )
        for idx, chapter in enumerate(expanded_chapters, start=1)
    ]

    return (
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
        f"  <docTitle><text>{escape_xml_text(title)}</text></docTitle>\n"
        "  <navMap>\n"
        + "\n".join(nav_points)
        + "\n  </navMap>\n"
        "</ncx>\n"
    )


def _build_container_xml() -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        "  <rootfiles>\n"
        '    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml" />\n'
        "  </rootfiles>\n"
        "</container>\n"
    )


def _build_cover_xhtml(lang: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
        '"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{lang}">\n'
        "<head><title>Cover</title></head>\n"
        '<body style="margin:0;padding:0;text-align:center;">\n'
        '  <div><img src="images/cover.png" alt="Cover" style="max-width:100%;max-height:100%;" /></div>\n'
        "</body>\n</html>\n"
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

    expanded_chapters = _expand_chapters(chapters, lang)
    book_uuid = f"urn:uuid:{uuid.uuid4()}"
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    font_filename: str | None = None
    font_bytes: bytes | None = None
    font_info: tuple[str, str] | None = None
    if options.embed_font:
        font_filename, font_bytes, font_media = _load_embedded_font(options.embed_font)
        font_info = (font_filename, font_media)

    cover_bytes = None if options.no_cover else generate_cover_png(options.title, options.author)

    content_opf = _build_content_opf(
        options=options,
        lang=lang,
        book_uuid=book_uuid,
        now_iso=now_iso,
        has_cover=cover_bytes is not None,
        font_info=font_info,
        images=images,
        expanded_chapters=expanded_chapters,
    )
    toc_ncx = _build_toc_ncx(options.title, book_uuid, expanded_chapters)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w") as zf:
        # EPUB OCF requires mimetype as the first entry, stored uncompressed.
        zf.writestr("mimetype", b"application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", _build_container_xml().encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", content_opf.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/toc.ncx", toc_ncx.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/style.css", build_css(font_filename).encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)

        if cover_bytes is not None:
            zf.writestr("OEBPS/images/cover.png", cover_bytes, compress_type=zipfile.ZIP_DEFLATED)
            zf.writestr("OEBPS/cover.xhtml", _build_cover_xhtml(lang).encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)

        if font_filename and font_bytes is not None:
            zf.writestr(f"OEBPS/fonts/{font_filename}", font_bytes, compress_type=zipfile.ZIP_DEFLATED)

        for asset in images.assets:
            zf.writestr(f"OEBPS/{asset.filename}", asset.data, compress_type=zipfile.ZIP_DEFLATED)

        for chapter in expanded_chapters:
            zf.writestr(f"OEBPS/{chapter.filename}", chapter.xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
