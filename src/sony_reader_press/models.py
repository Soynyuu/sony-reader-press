"""Domain models and option dataclasses for sony-reader-press."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class OptimizedImage:
    """Result of resizing and quantizing an image for E Ink."""

    data: bytes
    ext: str
    media_type: str
    width: int
    height: int


@dataclass
class ImageAsset:
    """An image packaged inside an EPUB archive."""

    filename: str
    media_type: str
    data: bytes
    width: int
    height: int


@dataclass
class Chapter:
    """A logical chapter before RMSDK size-splitting."""

    title: str
    body_xhtml: str
    source: str = ""


@dataclass(frozen=True)
class ExpandedChapter:
    """A single XHTML file inside an EPUB spine."""

    filename: str
    title: str
    xhtml: str


@dataclass(frozen=True)
class FeedEntry:
    """Normalized entry extracted from an RSS or Atom feed."""

    title: str
    link: str
    body_html: str


@dataclass
class EpubBuildOptions:
    """Configuration for building an EPUB 2.0.1 archive."""

    title: str
    author: str = "Unknown"
    lang: str = "auto"
    embed_font: Path | None = None
    no_images: bool = False
    no_cover: bool = False
    source_url: str = ""


@dataclass(frozen=True)
class PdfRasterOptions:
    """Options for converting PDF pages to 600x800 16-level grayscale images."""

    dpi: int = 200
    margin: float = 0.02
    white_threshold: int = 245
    split: Literal["none", "vertical", "2col"] = "none"
    landscape: bool = False
    gamma: float = 1.2
    contrast: float = 1.15


@dataclass(frozen=True)
class PdfVectorOptions:
    """Options for non-destructive PDF CropBox margin trimming."""

    margin: float = 0.02
    white_threshold: int = 245


@dataclass
class InspectionReport:
    """Validation result for an EPUB or PDF output file."""

    kind: str
    path: Path
    summary_line: str
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def status(self) -> Literal["FAIL", "WARN", "PASS"]:
        if self.errors:
            return "FAIL"
        if self.warnings:
            return "WARN"
        return "PASS"

    @property
    def exit_code(self) -> int:
        return 1 if self.errors else 0
