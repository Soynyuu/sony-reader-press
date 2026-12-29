---
name: sony-reader-press
description: >-
  Convert blogs, websites, RSS/Atom feeds, Markdown/HTML/text files, and PDFs
  into EPUB 2.0.1 or 600x800 16-level grayscale E Ink PDF files optimized for
  Sony Reader PRS-650 and compatible models (PRS-350, PRS-T1, PRS-T2), and
  inspect/validate files for compatibility. Use when the user asks to create
  ebooks or reading data for Sony Reader PRS-350, PRS-650, PRS-T1, or PRS-T2
  from web pages, blogs, feeds, local documents, or PDFs.
---

# sony-reader-press

Convert blogs, websites, RSS/Atom feeds, local documents, and PDFs into files tailored for **Sony Reader PRS-350 / PRS-650 / PRS-T1 / PRS-T2** (E Ink Pearl, 600×800 px, 16-level grayscale, Adobe RMSDK EPUB 2.0.1).

## Format Decision Guide

Choose the output format and mode based on the source material:

| Source Material | Recommended Command | Output |
| :--- | :--- | :--- |
| Blog posts, web articles, documentation URLs | `web <urls...> -o out.epub` | Reflowable EPUB 2.0.1 |
| RSS / Atom blog feeds (multiple posts) | `feed <feed_url> -o out.epub` | Multi-chapter EPUB 2.0.1 |
| Markdown, HTML, or plain text files | `web <files...> -o out.epub` | Reflowable EPUB 2.0.1 |
| Scanned PDF, 2-column paper, vertical Japanese PDF, or complex layout | `pdf <in.pdf> -o out.pdf --mode raster` | 600×800 16-gray PDF |
| Clean digital single-column PDF with wide margins | `pdf <in.pdf> -o out.pdf --mode vector` | Margin-cropped vector PDF |
| Text-heavy digital PDF wanting resizable PRS-650 fonts | `pdf <in.pdf> -o out.epub --mode epub` | Reflowable EPUB 2.0.1 |

## Workflow

All commands run self-contained via `uv run` (PEP 723 inline dependencies; no manual venv or pip install required).

### 1. Convert Web Pages, Blogs, or Local Docs (`web`)

```bash
uv run ./scripts/sony_reader_press.py web "https://example.com/post" -o output.epub
```

Multiple URLs or local files (`.md`, `.html`, `.txt`) can be combined into one multi-chapter EPUB:

```bash
uv run ./scripts/sony_reader_press.py web ch1.md ch2.md "https://example.com/ch3" \
  --title "My Collection" --author "Author Name" -o collection.epub
```

Useful flags:
- `--title`, `--author`, `--lang` (`ja` / `en`, auto-detected by default)
- `--embed-font /path/to/font.ttf` (recommended for Japanese text on international PRS-650 firmware)
- `--no-images` (text-only), `--no-cover` (skip auto-generated 600×800 cover)

### 2. Convert RSS / Atom Feeds (`feed`)

```bash
uv run ./scripts/sony_reader_press.py feed "https://example.com/feed.xml" --limit 10 -o feed.epub
```

Use `--fetch-full` if the feed only provides short excerpts and you want to fetch each article's full page.

### 3. Optimize PDFs for 6-inch E Ink (`pdf`)

```bash
# Default: auto-crop margins, enhance contrast, resize to 600x800 16-level grayscale
uv run ./scripts/sony_reader_press.py pdf input.pdf -o output_prs.pdf

# 2-column academic paper (split left/right columns + top/bottom)
uv run ./scripts/sony_reader_press.py pdf paper.pdf -o paper_prs.pdf --mode raster --split 2col

# Tall single-column page (split top/bottom halves) or landscape mode
uv run ./scripts/sony_reader_press.py pdf slides.pdf -o slides_prs.pdf --landscape

# Vector margin crop (fast, tiny file, keeps sharp vector text)
uv run ./scripts/sony_reader_press.py pdf clean.pdf -o clean_prs.pdf --mode vector

# Reflowable EPUB 2 extraction from text PDF
uv run ./scripts/sony_reader_press.py pdf book.pdf -o book_prs.epub --mode epub
```

### 4. Validate Output (`inspect`) — Mandatory

Always run `inspect` on every generated `.epub` or `.pdf` before delivering it to the user:

```bash
uv run ./scripts/sony_reader_press.py inspect output.epub
```

Confirm it reports `PASS` (or `WARN` with acceptable notes) and exits with code `0`. If it reports `FAIL`, fix the cause and re-run.

## Reference

See [sony-reader-specs.md](./references/sony-reader-specs.md) for detailed Sony Reader hardware constraints, Japanese/EPUB 2 notes, and USB transfer instructions.
