# Sony Reader PRS-350 / PRS-650 / PRS-T1 / PRS-T2 Specifications & Conversion Guide

## Hardware & Display

All four models share the same **600 × 800 px** resolution, **16-level grayscale E Ink Pearl** display, and **EPUB 2.0.1 (Adobe RMSDK)** engine:

| Model | Screen | Resolution | Grayscale |
| :--- | :--- | :--- | :--- |
| **PRS-350** (Pocket Edition, 2010) | 5-inch E Ink Pearl | **600 × 800 px** (3:4, ~200 ppi) | 16-level grayscale |
| **PRS-650** (Touch Edition, 2010) | 6-inch E Ink Pearl | **600 × 800 px** (3:4, ~167 ppi) | 16-level grayscale |
| **PRS-T1** (Wi-Fi, 2011) | 6-inch E Ink Pearl | **600 × 800 px** (3:4, ~167 ppi) | 16-level grayscale |
| **PRS-T2** (Wi-Fi, 2012) | 6-inch E Ink Pearl | **600 × 800 px** (3:4, ~167 ppi) | 16-level grayscale |

Supported Formats: EPUB (2.0.1 / Adobe DRM), PDF, TXT, JPEG, GIF, PNG, BMP (plus BBeB/RTF/Audio on PRS-350/650/T1).

---

## EPUB 2.0.1 (Adobe RMSDK) Constraints

The PRS-650 uses an older **Adobe Reader Mobile SDK (RMSDK)** based on **EPUB 2.0 / 2.0.1**. Modern EPUB 3 files often fail to render, ignore navigation, or crash on the device.

1. **Strict EPUB 2.0.1 Packaging**:
   - `mimetype` MUST be the first entry in the ZIP archive, stored **uncompressed** (`ZIP_STORED`), with exact bytes `application/epub+zip` (no trailing newline).
   - `content.opf` MUST declare `version="2.0"` and include Dublin Core metadata (`dc:title`, `dc:creator`, `dc:language`, `dc:identifier`).
   - `toc.ncx` is **mandatory** for chapter navigation (`navMap`) and must match `dc:identifier` in `dtb:uid`.
2. **XHTML 1.1 & Chapter Size Limit**:
   - Every content file must be valid XHTML 1.1 (`xmlns="http://www.w3.org/1999/xhtml"`).
   - HTML5 semantic tags (`<article>`, `<section>`, `<main>`, `<nav>`, `<figure>`, etc.) are converted to `<div>`.
   - Old RMSDK fails or becomes sluggish if a single XHTML flow exceeds **~260 KB**. `prs650_press.py` automatically splits chapters safely under **180 KB** at block boundaries.
3. **CSS Limitations**:
   - Avoid CSS3 `flexbox`, `grid`, `calc()`, `rem`, or complex pseudo-elements.
   - Use simple block rules, `#000000` text, `line-height: 1.6`, and `pre { white-space: pre-wrap; word-wrap: break-word; }`.
4. **Images**:
   - High-resolution color images waste memory and dither poorly on 16-level E Ink.
   - Resize images to fit within **560 × 720 px** and convert to 16-level grayscale.

---

## Japanese Language Support

- **Japanese-market PRS-650**: Includes **Iwata Mincho** system font for horizontal UTF-8 EPUB 2.0.1 text.
- **EPUB Vertical Writing (`縦書き`)**: Because the PRS-650's EPUB 2 RMSDK does not natively support EPUB 3 `writing-mode: vertical-rl`, vertical Japanese documents or fixed-layout books should be converted to **600 × 800 E Ink PDFs** (`pdf --mode raster`).
- **International PRS-650 Units**: Western firmware units lack built-in CJK fonts. Use `--embed-font /path/to/font.ttf` (e.g., Noto Serif JP or Hiragino) when generating EPUBs for non-Japanese firmware.

---

## PDF Optimization Guide

Because PRS-650 PDF reflow is limited and real-time zoom/margin-cut can be slow or noisy on scanned pages, pre-optimizing PDFs on a computer gives far better readability:

| Mode | Best For | Behavior |
| :--- | :--- | :--- |
| `--mode raster` (default) | Scanned books, 2-column papers, vertical Japanese PDFs, complex diagrams | Renders at `--dpi 200`, auto-crops white margins, applies `--split` (`none`, `vertical`, `2col`), enhances contrast/gamma, resizes to `600×800` (or `800×600` with `--landscape`), quantizes to 16-level grayscale. |
| `--mode vector` | Clean digital-born single-column PDFs with wide margins | Computes ink bounding box and updates PDF `CropBox`/`MediaBox` without rasterizing, keeping vector text sharp and file size tiny. |
| `--mode epub` | Text-heavy digital PDFs where you want resizable PRS-650 fonts | Extracts headings, paragraphs, and images into a reflowable EPUB 2.0.1 file. |

---

## USB Transfer to Sony Reader

1. Connect the Sony Reader via USB.
2. Mount the `READER` volume (and optionally an inserted SD / microSD card).
3. Copy `.epub` or `.pdf` files into:
   - **PRS-350 / PRS-650**: `READER/database/media/books/` (or the root of `READER` / SD card).
   - **PRS-T1 / PRS-T2**: `READER/Sony_Reader/media/books/` (or the root of `READER` / microSD card).
4. **Safely eject** the volume (`diskutil eject /Volumes/READER` on macOS) and wait a few seconds for the device to index the new books.
