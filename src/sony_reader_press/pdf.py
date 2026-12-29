"""PDF optimization (600x800 16-gray raster, vector CropBox trim, and EPUB extraction)."""

from __future__ import annotations

import re
from pathlib import Path

import pypdf
import pypdfium2 as pdfium
from PIL import Image, ImageEnhance, ImageOps

from sony_reader_press.constants import (
    COLUMN_OVERLAP_RATIO,
    PRS650_DPI,
    PRS650_HEIGHT,
    PRS650_WIDTH,
    TALL_COLUMN_ASPECT_RATIO,
    VERTICAL_OVERLAP_RATIO,
)
from sony_reader_press.epub import build_epub2
from sony_reader_press.images import ImageCollector, optimize_epub_image, quantize_16_gray
from sony_reader_press.models import Chapter, EpubBuildOptions, PdfRasterOptions, PdfVectorOptions
from sony_reader_press.text import escape_xml_text


def _find_ink_bbox(gray_img: Image.Image, white_threshold: int = 245) -> tuple[int, int, int, int] | None:
    """Find the bounding box of non-white pixels below white_threshold."""
    bw = gray_img.point(lambda p: 255 if p < white_threshold else 0)
    return bw.getbbox()


def _crop_with_margin(
    img: Image.Image,
    bbox: tuple[int, int, int, int] | None,
    margin_frac: float,
) -> Image.Image:
    if not bbox:
        return img
    x0, y0, x1, y1 = bbox
    pad_x = int(img.width * margin_frac)
    pad_y = int(img.height * margin_frac)
    return img.crop((
        max(0, x0 - pad_x),
        max(0, y0 - pad_y),
        min(img.width, x1 + pad_x),
        min(img.height, y1 + pad_y),
    ))


def _split_vertically(img: Image.Image) -> list[Image.Image]:
    width, height = img.size
    mid_y = height // 2
    overlap_y = int(height * VERTICAL_OVERLAP_RATIO)
    return [
        img.crop((0, 0, width, min(height, mid_y + overlap_y))),
        img.crop((0, max(0, mid_y - overlap_y), width, height)),
    ]


def _split_page_regions(img: Image.Image, split_mode: str) -> list[Image.Image]:
    if split_mode == "vertical":
        return _split_vertically(img)

    if split_mode == "2col":
        width, height = img.size
        mid_x = width // 2
        overlap_x = int(width * COLUMN_OVERLAP_RATIO)
        left_col = img.crop((0, 0, min(width, mid_x + overlap_x), height))
        right_col = img.crop((max(0, mid_x - overlap_x), 0, width, height))
        regions: list[Image.Image] = []
        for col in (left_col, right_col):
            if col.height > col.width * TALL_COLUMN_ASPECT_RATIO:
                regions.extend(_split_vertically(col))
            else:
                regions.append(col)
        return regions

    return [img]


def _fit_to_canvas(
    img: Image.Image,
    target_w: int,
    target_h: int,
    gamma: float,
    contrast: float,
) -> Image.Image:
    if gamma != 1.0:
        inv_gamma = 1.0 / gamma
        img = img.point(lambda p: int(((p / 255.0) ** inv_gamma) * 255))
    if contrast != 1.0:
        img = ImageEnhance.Contrast(img).enhance(contrast)

    fitted = ImageOps.contain(img, (target_w, target_h), method=Image.Resampling.LANCZOS)
    fitted = quantize_16_gray(fitted)
    canvas = Image.new("L", (target_w, target_h), color=255)
    offset_x = (target_w - fitted.width) // 2
    offset_y = (target_h - fitted.height) // 2
    canvas.paste(fitted, (offset_x, offset_y))
    return canvas


def _map_pixel_bbox_to_pdf_cropbox(
    bbox: tuple[int, int, int, int],
    img_width: int,
    img_height: int,
    box: pypdf.generic.RectangleObject,
    margin_frac: float,
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Convert top-left pixel bbox to bottom-left PDF CropBox coordinates."""
    x0, y0, x1, y1 = bbox
    origin_x, origin_y = float(box.left), float(box.bottom)
    page_w, page_h = float(box.width), float(box.height)
    scale_x = page_w / img_width
    scale_y = page_h / img_height
    pad_x = page_w * margin_frac
    pad_y = page_h * margin_frac

    pdf_x0 = max(origin_x, origin_x + x0 * scale_x - pad_x)
    pdf_x1 = min(origin_x + page_w, origin_x + x1 * scale_x + pad_x)
    # Image y=0 is at the top, whereas PDF y=0 is at the bottom.
    pdf_y0 = max(origin_y, origin_y + (img_height - y1) * scale_y - pad_y)
    pdf_y1 = min(origin_y + page_h, origin_y + (img_height - y0) * scale_y + pad_y)
    return (pdf_x0, pdf_y0), (pdf_x1, pdf_y1)


def convert_pdf_raster(in_path: Path, out_path: Path, options: PdfRasterOptions) -> None:
    """Render PDF pages, crop margins, split if requested, and save 600x800 16-gray PDF."""
    target_w, target_h = (PRS650_HEIGHT, PRS650_WIDTH) if options.landscape else (PRS650_WIDTH, PRS650_HEIGHT)
    rendered_pages: list[Image.Image] = []

    pdf = pdfium.PdfDocument(str(in_path))
    try:
        for page in pdf:
            pil_page = page.render(scale=options.dpi / 72.0).to_pil().convert("L")
            bbox = _find_ink_bbox(pil_page, white_threshold=options.white_threshold)
            cropped = _crop_with_margin(pil_page, bbox, options.margin)
            for region in _split_page_regions(cropped, options.split):
                rendered_pages.append(
                    _fit_to_canvas(region, target_w, target_h, options.gamma, options.contrast)
                )
    finally:
        pdf.close()

    if not rendered_pages:
        raise ValueError(f"PDF has no renderable pages: {in_path}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    rendered_pages[0].save(
        str(out_path),
        format="PDF",
        resolution=PRS650_DPI,
        save_all=True,
        append_images=rendered_pages[1:],
    )


def convert_pdf_vector(in_path: Path, out_path: Path, options: PdfVectorOptions) -> None:
    """Trim white margins by updating each page's PDF CropBox without rasterizing."""
    pdf = pdfium.PdfDocument(str(in_path))
    reader = pypdf.PdfReader(str(in_path))
    writer = pypdf.PdfWriter()
    try:
        for idx, page in enumerate(reader.pages):
            img = pdf[idx].render(scale=1.0).to_pil().convert("L")
            bbox = _find_ink_bbox(img, white_threshold=options.white_threshold)
            if bbox:
                lower_left, upper_right = _map_pixel_bbox_to_pdf_cropbox(
                    bbox=bbox,
                    img_width=img.width,
                    img_height=img.height,
                    box=page.cropbox,
                    margin_frac=options.margin,
                )
                page.cropbox.lower_left = lower_left
                page.cropbox.upper_right = upper_right
            writer.add_page(page)
    finally:
        pdf.close()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as f:
        writer.write(f)


def convert_pdf_to_epub(in_path: Path, out_path: Path, options: EpubBuildOptions) -> None:
    """Extract text and images from a PDF and package them as EPUB 2.0.1."""
    reader = pypdf.PdfReader(str(in_path))
    images = ImageCollector()
    chapters: list[Chapter] = []

    for page_idx, page in enumerate(reader.pages, start=1):
        html_parts: list[str] = []
        raw_text = page.extract_text() or ""
        for para in re.split(r"\n\s*\n", raw_text):
            cleaned = " ".join(line.strip() for line in para.splitlines() if line.strip())
            if cleaned:
                html_parts.append(f"<p>{escape_xml_text(cleaned)}</p>")

        if not options.no_images:
            for img_file in getattr(page, "images", []):
                try:
                    optimized = optimize_epub_image(img_file.data)
                    fname = images.add_raw_png(optimized.data, optimized.width, optimized.height)
                    html_parts.append(f'<img src="{fname}" alt="Figure" />')
                except Exception:
                    pass

        if html_parts:
            chapters.append(Chapter(title=f"Page {page_idx}", body_xhtml="\n".join(html_parts)))

    if not chapters:
        chapters.append(
            Chapter(
                title="Document",
                body_xhtml="<p>(No extractable text found in PDF; try --mode raster)</p>",
            )
        )

    meta = reader.metadata or {}
    resolved_title = options.title or (str(meta.get("/Title") or "").strip() or in_path.stem)
    resolved_author = options.author or (str(meta.get("/Author") or "").strip() or "sony-reader-press")
    resolved_options = EpubBuildOptions(
        title=resolved_title,
        author=resolved_author,
        lang=options.lang,
        embed_font=options.embed_font,
        no_images=options.no_images,
        no_cover=options.no_cover,
        source_url=options.source_url,
    )
    build_epub2(chapters=chapters, images=images, options=resolved_options, output_path=out_path)
