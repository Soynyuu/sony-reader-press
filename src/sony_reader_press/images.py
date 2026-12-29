"""Image optimization, deduplication, and E Ink cover generation."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from urllib.parse import urljoin

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

from sony_reader_press.constants import (
    EINK_GRAY_STEP,
    EPUB_IMAGE_CONTRAST,
    EPUB_IMAGE_MAX_HEIGHT,
    EPUB_IMAGE_MAX_WIDTH,
    PRS650_HEIGHT,
    PRS650_WIDTH,
    SYSTEM_CJK_FONTS,
)
from sony_reader_press.models import ImageAsset, OptimizedImage
from sony_reader_press.text import fetch_bytes, is_http_url

_COVER_OUTER_MARGIN = 28
_COVER_INNER_MARGIN = 38
_COVER_TEXT_MARGIN_X = 60
_COVER_TITLE_START_Y = 180
_COVER_TITLE_LINE_GAP = 16
_COVER_RULE_GAP = 24
_COVER_AUTHOR_GAP = 52
_COVER_AUTHOR_LINE_GAP = 10
_COVER_FOOTER_OFFSET_Y = 80


def quantize_16_gray(img: Image.Image) -> Image.Image:
    """Convert an image to 16-level grayscale for E Ink Pearl displays."""
    gray = img.convert("L")
    return gray.point(lambda p: (p // EINK_GRAY_STEP) * EINK_GRAY_STEP)


def optimize_epub_image(raw: bytes) -> OptimizedImage:
    """Resize and convert an image to 16-level grayscale PNG for Sony Reader."""
    with Image.open(io.BytesIO(raw)) as im:
        if im.mode in ("RGBA", "LA", "P"):
            rgba = im.convert("RGBA")
            background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            background.paste(rgba, mask=rgba.split()[3])
            gray = background.convert("L")
        else:
            gray = im.convert("L")

        if gray.width > EPUB_IMAGE_MAX_WIDTH or gray.height > EPUB_IMAGE_MAX_HEIGHT:
            gray.thumbnail((EPUB_IMAGE_MAX_WIDTH, EPUB_IMAGE_MAX_HEIGHT), Image.Resampling.LANCZOS)

        gray = ImageEnhance.Contrast(gray).enhance(EPUB_IMAGE_CONTRAST)
        gray = quantize_16_gray(gray)

        out = io.BytesIO()
        gray.save(out, format="PNG", optimize=True)
        return OptimizedImage(
            data=out.getvalue(),
            ext="png",
            media_type="image/png",
            width=gray.width,
            height=gray.height,
        )


class ImageCollector:
    """Deduplicates and stores optimized images for an EPUB."""

    def __init__(self) -> None:
        self.assets: list[ImageAsset] = []
        self._by_key: dict[str, str] = {}

    def _resolve_and_read_ref(self, ref: str, base: str | Path | None) -> tuple[str, bytes] | None:
        """Resolve an image URL or relative path and return (cache_key, raw_bytes)."""
        if is_http_url(ref):
            if ref in self._by_key:
                return ref, b""
            raw, _ = fetch_bytes(ref)
            return ref, raw

        if isinstance(base, str) and is_http_url(base):
            resolved_url = urljoin(base, ref)
            if resolved_url in self._by_key:
                return resolved_url, b""
            raw, _ = fetch_bytes(resolved_url)
            return resolved_url, raw

        base_dir = base if isinstance(base, Path) else Path(".")
        path = (base_dir / ref).resolve()
        resolved_path = str(path)
        if resolved_path in self._by_key:
            return resolved_path, b""
        if not path.is_file():
            return None
        return resolved_path, path.read_bytes()

    def add_from_ref(self, ref: str, base: str | Path | None) -> str | None:
        """Fetch/read, optimize, and register an image reference; returns EPUB-relative path."""
        cleaned_ref = ref.strip()
        if not cleaned_ref or cleaned_ref.startswith("data:"):
            return None

        try:
            resolved = self._resolve_and_read_ref(cleaned_ref, base)
            if resolved is None:
                return None
            cache_key, raw = resolved
            if cache_key in self._by_key:
                return self._by_key[cache_key]
            optimized = optimize_epub_image(raw)
        except Exception as exc:
            print(f"[warn] Skipping image {cleaned_ref}: {exc}", file=sys.stderr)
            return None

        idx = len(self.assets) + 1
        filename = f"images/img_{idx:03d}.{optimized.ext}"
        self.assets.append(
            ImageAsset(
                filename=filename,
                media_type=optimized.media_type,
                data=optimized.data,
                width=optimized.width,
                height=optimized.height,
            )
        )
        self._by_key[cache_key] = filename
        return filename

    def add_raw_png(self, png_bytes: bytes, width: int, height: int, name_prefix: str = "pdfimg") -> str:
        """Register an already-encoded PNG image and return its EPUB-relative path."""
        idx = len(self.assets) + 1
        filename = f"images/{name_prefix}_{idx:03d}.png"
        self.assets.append(
            ImageAsset(
                filename=filename,
                media_type="image/png",
                data=png_bytes,
                width=width,
                height=height,
            )
        )
        return filename


def _load_cover_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path_str in SYSTEM_CJK_FONTS:
        font_path = Path(path_str)
        if font_path.is_file():
            try:
                return ImageFont.truetype(str(font_path), size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_text_for_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    """Wrap text character-by-character so CJK and Latin titles both fit max_width."""
    lines: list[str] = []
    current = ""
    for ch in text:
        if ch == "\n":
            lines.append(current)
            current = ""
            continue
        candidate = current + ch
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) > max_width and current:
            lines.append(current)
            current = ch
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def generate_cover_png(title: str, author: str) -> bytes:
    """Generate a crisp 600x800 16-level grayscale cover image for Sony Reader."""
    img = Image.new("L", (PRS650_WIDTH, PRS650_HEIGHT), color=255)
    draw = ImageDraw.Draw(img)

    # Minimalist double border frame
    draw.rectangle(
        [_COVER_OUTER_MARGIN, _COVER_OUTER_MARGIN, PRS650_WIDTH - _COVER_OUTER_MARGIN, PRS650_HEIGHT - _COVER_OUTER_MARGIN],
        outline=0,
        width=3,
    )
    draw.rectangle(
        [_COVER_INNER_MARGIN, _COVER_INNER_MARGIN, PRS650_WIDTH - _COVER_INNER_MARGIN, PRS650_HEIGHT - _COVER_INNER_MARGIN],
        outline=128,
        width=1,
    )

    title_font = _load_cover_font(36)
    author_font = _load_cover_font(22)
    footer_font = _load_cover_font(16)

    max_text_width = PRS650_WIDTH - (_COVER_TEXT_MARGIN_X * 2)
    title_lines = _wrap_text_for_width(draw, title, title_font, max_text_width)[:8]

    y = _COVER_TITLE_START_Y
    for line in title_lines:
        draw.text((_COVER_TEXT_MARGIN_X, y), line, fill=0, font=title_font)
        bbox = draw.textbbox((0, 0), line, font=title_font)
        y += (bbox[3] - bbox[1]) + _COVER_TITLE_LINE_GAP

    rule_y = y + _COVER_RULE_GAP
    draw.line([(_COVER_TEXT_MARGIN_X, rule_y), (PRS650_WIDTH - _COVER_TEXT_MARGIN_X, rule_y)], fill=64, width=2)

    if author:
        author_lines = _wrap_text_for_width(draw, author, author_font, max_text_width)[:3]
        ay = y + _COVER_AUTHOR_GAP
        for line in author_lines:
            draw.text((_COVER_TEXT_MARGIN_X, ay), line, fill=32, font=author_font)
            bbox = draw.textbbox((0, 0), line, font=author_font)
            ay += (bbox[3] - bbox[1]) + _COVER_AUTHOR_LINE_GAP

    draw.text((_COVER_TEXT_MARGIN_X, PRS650_HEIGHT - _COVER_FOOTER_OFFSET_Y), "Sony Reader Edition", fill=96, font=footer_font)

    quantized = quantize_16_gray(img)
    buf = io.BytesIO()
    quantized.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
