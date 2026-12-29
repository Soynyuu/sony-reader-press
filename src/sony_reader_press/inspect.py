"""Compatibility inspection for generated EPUB 2.0.1 and PDF files."""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pypdf
from PIL import Image

from sony_reader_press.constants import (
    PDF_LANDSCAPE_RATIO_RANGE,
    PDF_LARGE_FILE_MB,
    PDF_PORTRAIT_RATIO_RANGE,
    PRS650_HEIGHT,
    PRS650_WIDTH,
    RMSDK_CHAPTER_LIMIT_BYTES,
)
from sony_reader_press.models import InspectionReport


def inspect_epub(path: Path) -> InspectionReport:
    """Validate an EPUB file against EPUB 2.0.1 and Sony Reader RMSDK constraints."""
    errors: list[str] = []
    warnings: list[str] = []
    xhtml_count = 0
    max_xhtml_bytes = 0
    img_count = 0
    max_img_dim = (0, 0)

    with zipfile.ZipFile(path, "r") as zf:
        infos = zf.infolist()
        if not infos:
            return InspectionReport(
                kind="EPUB 2.0.1",
                path=path,
                summary_line="",
                errors=["Empty ZIP archive"],
            )

        if infos[0].filename != "mimetype":
            errors.append(f"First ZIP entry must be 'mimetype', found '{infos[0].filename}'")
        if infos[0].compress_type != zipfile.ZIP_STORED:
            errors.append("mimetype entry must be uncompressed (ZIP_STORED)")
        if zf.read("mimetype") != b"application/epub+zip":
            errors.append("mimetype content must be exactly 'application/epub+zip'")

        names = set(zf.namelist())
        if "META-INF/container.xml" not in names:
            errors.append("Missing META-INF/container.xml")

        opf_paths = [name for name in names if name.endswith(".opf")]
        if not opf_paths:
            errors.append("Missing .opf package file")
        else:
            opf_root = ET.fromstring(zf.read(opf_paths[0]))
            if opf_root.attrib.get("version") != "2.0":
                errors.append(f"OPF version must be '2.0', got '{opf_root.attrib.get('version')}'")

        if not any(name.endswith(".ncx") for name in names):
            errors.append("Missing toc.ncx (required for EPUB 2.0.1)")

        for name in sorted(names):
            if name.endswith((".xhtml", ".html")):
                xhtml_count += 1
                raw = zf.read(name)
                max_xhtml_bytes = max(max_xhtml_bytes, len(raw))
                if len(raw) > RMSDK_CHAPTER_LIMIT_BYTES:
                    errors.append(f"{name} is {len(raw):,} bytes (> 260 KB RMSDK limit)")
                try:
                    ET.fromstring(raw)
                except ET.ParseError as exc:
                    errors.append(f"Invalid XML in {name}: {exc}")
            elif name.lower().endswith((".png", ".jpg", ".jpeg", ".gif")):
                img_count += 1
                with Image.open(io.BytesIO(zf.read(name))) as im:
                    max_img_dim = (max(max_img_dim[0], im.width), max(max_img_dim[1], im.height))
                    if im.width > PRS650_WIDTH or im.height > PRS650_HEIGHT:
                        warnings.append(f"Image {name} is {im.width}x{im.height} (> 600x800)")
                    if im.mode not in ("L", "1"):
                        warnings.append(f"Image {name} is mode '{im.mode}' (expected grayscale 'L')")

    summary = (
        f"  Size: {path.stat().st_size:,} bytes | XHTML files: {xhtml_count} "
        f"(max {max_xhtml_bytes:,} B) | Images: {img_count} (max {max_img_dim[0]}x{max_img_dim[1]})"
    )
    return InspectionReport(
        kind="EPUB 2.0.1",
        path=path,
        summary_line=summary,
        warnings=warnings,
        errors=errors,
    )


def inspect_pdf(path: Path) -> InspectionReport:
    """Validate a PDF file's page count, aspect ratio, and size for Sony Reader."""
    warnings: list[str] = []
    reader = pypdf.PdfReader(str(path))
    pages = len(reader.pages)
    if pages == 0:
        return InspectionReport(
            kind="PDF",
            path=path,
            summary_line="",
            errors=[f"PDF has 0 pages: {path}"],
        )

    box = reader.pages[0].cropbox
    width = float(box.width)
    height = float(box.height)
    ratio = width / height if height else 0.0

    in_portrait = PDF_PORTRAIT_RATIO_RANGE[0] <= ratio <= PDF_PORTRAIT_RATIO_RANGE[1]
    in_landscape = PDF_LANDSCAPE_RATIO_RANGE[0] <= ratio <= PDF_LANDSCAPE_RATIO_RANGE[1]
    if not (in_portrait or in_landscape):
        warnings.append(f"Aspect ratio {ratio:.2f} differs from PRS-650 3:4 (0.75) or 4:3 (1.33)")

    file_mb = path.stat().st_size / (1024 * 1024)
    if file_mb > PDF_LARGE_FILE_MB:
        warnings.append(f"Large file ({file_mb:.1f} MB) may load slowly on PRS-650")

    summary = (
        f"  Pages: {pages} | Size: {path.stat().st_size:,} bytes | "
        f"First page: {width:.1f}x{height:.1f} pt (ratio {ratio:.2f})"
    )
    return InspectionReport(
        kind="PDF",
        path=path,
        summary_line=summary,
        warnings=warnings,
    )


def inspect_file(path: Path) -> InspectionReport:
    """Dispatch inspection based on file extension (.epub or .pdf)."""
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")
    suffix = path.suffix.lower()
    if suffix == ".epub":
        return inspect_epub(path)
    if suffix == ".pdf":
        return inspect_pdf(path)
    raise ValueError(f"Unsupported file type: {path.suffix}")


def format_inspection_report(report: InspectionReport) -> str:
    """Format an InspectionReport for CLI output."""
    lines = [f"[{report.status}] {report.kind} Inspection: {report.path}"]
    if report.summary_line:
        lines.append(report.summary_line)
    for warning in report.warnings:
        lines.append(f"  WARN: {warning}")
    for error in report.errors:
        lines.append(f"  FAIL: {error}")
    return "\n".join(lines)
