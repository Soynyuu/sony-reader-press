"""Command-line interface for sony-reader-press."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence
from urllib.parse import urlparse

from sony_reader_press.epub import build_epub2
from sony_reader_press.images import ImageCollector
from sony_reader_press.inspect import format_inspection_report, inspect_file
from sony_reader_press.models import EpubBuildOptions, PdfRasterOptions, PdfVectorOptions
from sony_reader_press.pdf import convert_pdf_raster, convert_pdf_to_epub, convert_pdf_vector
from sony_reader_press.sources import (
    extract_chapter_from_source,
    extract_chapters_from_feed,
    parse_feed_xml,
)
from sony_reader_press.text import fetch_bytes, is_http_url


def _epub_options_from_args(
    args: argparse.Namespace,
    *,
    title: str,
    author: str,
    source_url: str = "",
) -> EpubBuildOptions:
    return EpubBuildOptions(
        title=title,
        author=author,
        lang=args.lang,
        embed_font=Path(args.embed_font) if args.embed_font else None,
        no_images=args.no_images,
        no_cover=args.no_cover,
        source_url=source_url,
    )


def cmd_web(args: argparse.Namespace) -> int:
    images = ImageCollector()
    chapters = [extract_chapter_from_source(inp, images, args.no_images) for inp in args.inputs]

    title = args.title or (chapters[0].title if len(chapters) == 1 else "Web Collection")
    author = args.author or (
        urlparse(args.inputs[0]).netloc if is_http_url(args.inputs[0]) else "sony-reader-press"
    )
    source_url = args.inputs[0] if len(args.inputs) == 1 and is_http_url(args.inputs[0]) else ""

    out_path = Path(args.output)
    options = _epub_options_from_args(args, title=title, author=author, source_url=source_url)
    build_epub2(chapters=chapters, images=images, options=options, output_path=out_path)
    print(f"Created EPUB 2.0.1: {out_path} ({out_path.stat().st_size:,} bytes, {len(chapters)} chapter(s))")
    return 0


def cmd_feed(args: argparse.Namespace) -> int:
    raw_bytes, _ = fetch_bytes(args.feed_url)
    parsed_title, entries = parse_feed_xml(raw_bytes, default_title="RSS Feed", limit=args.limit)
    if not entries:
        raise ValueError(f"No entries found in feed: {args.feed_url}")

    images = ImageCollector()
    chapters = extract_chapters_from_feed(
        feed_url=args.feed_url,
        entries=entries,
        images=images,
        no_images=args.no_images,
        fetch_full=args.fetch_full,
    )

    out_path = Path(args.output)
    options = _epub_options_from_args(
        args,
        title=args.title or parsed_title,
        author=args.author or urlparse(args.feed_url).netloc,
        source_url=args.feed_url,
    )
    build_epub2(chapters=chapters, images=images, options=options, output_path=out_path)
    print(f"Created EPUB 2.0.1 from feed: {out_path} ({len(chapters)} entries)")
    return 0


def cmd_pdf(args: argparse.Namespace) -> int:
    in_path = Path(args.input)
    if not in_path.is_file():
        raise FileNotFoundError(f"PDF not found: {in_path}")
    out_path = Path(args.output)

    if args.mode == "raster":
        convert_pdf_raster(
            in_path,
            out_path,
            PdfRasterOptions(
                dpi=args.dpi,
                margin=args.margin,
                white_threshold=args.white_threshold,
                split=args.split,
                landscape=args.landscape,
                gamma=args.gamma,
                contrast=args.contrast,
            ),
        )
    elif args.mode == "vector":
        convert_pdf_vector(
            in_path,
            out_path,
            PdfVectorOptions(
                margin=args.margin,
                white_threshold=args.white_threshold,
            ),
        )
    elif args.mode == "epub":
        convert_pdf_to_epub(
            in_path,
            out_path,
            _epub_options_from_args(
                args,
                title=args.title or "",
                author=args.author or "",
            ),
        )

    print(f"Created {args.mode.upper()} output: {out_path} ({out_path.stat().st_size:,} bytes)")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    path = Path(args.file)
    try:
        report = inspect_file(path)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1

    print(format_inspection_report(report))
    return report.exit_code


def _add_epub_metadata_flags(parser: argparse.ArgumentParser, *, output_required: bool = True, help_suffix: str = "") -> None:
    if output_required:
        parser.add_argument("-o", "--output", required=True, help="Output .epub path")
    parser.add_argument("--title", default=None, help=f"Book title{help_suffix}")
    parser.add_argument("--author", default=None, help=f"Book author{help_suffix}")
    parser.add_argument("--lang", default="auto", help=f"Language code (auto, ja, en){help_suffix}")
    parser.add_argument("--embed-font", default=None, help=f"Path to .ttf or .otf font to embed{help_suffix}")
    parser.add_argument("--no-images", action="store_true", help=f"Strip all images{help_suffix}")
    parser.add_argument("--no-cover", action="store_true", help=f"Do not generate a cover page{help_suffix}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sony-reader-press",
        description="Convert web/docs/PDFs for Sony Reader PRS-350/650/T1/T2.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_web = sub.add_parser("web", help="Convert URLs or local MD/HTML/TXT files into EPUB 2.0.1")
    p_web.add_argument("inputs", nargs="+", help="HTTP(S) URLs or local files")
    _add_epub_metadata_flags(p_web)
    p_web.set_defaults(func=cmd_web)

    p_feed = sub.add_parser("feed", help="Convert an RSS/Atom feed into a multi-chapter EPUB 2.0.1")
    p_feed.add_argument("feed_url", help="RSS or Atom feed URL")
    p_feed.add_argument("--limit", type=int, default=10, help="Max entries to include (default: 10)")
    p_feed.add_argument("--fetch-full", action="store_true", help="Always fetch full article pages")
    _add_epub_metadata_flags(p_feed)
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
    _add_epub_metadata_flags(p_pdf, output_required=False, help_suffix=" (epub mode)")
    p_pdf.set_defaults(func=cmd_pdf)

    p_ins = sub.add_parser("inspect", help="Validate an EPUB or PDF for PRS-650 compatibility")
    p_ins.add_argument("file", help="Path to .epub or .pdf")
    p_ins.set_defaults(func=cmd_inspect)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
