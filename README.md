# sony-reader-press

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![uv](https://img.shields.io/badge/uv-zero--setup-purple.svg)](https://docs.astral.sh/uv/)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-skills.sh-green.svg)](./SKILL.md)

**English** | [日本語](./README.ja.md)

**`sony-reader-press`** is an open-source **Agent Skill** and **zero-setup Python CLI** that converts blogs, websites, RSS/Atom feeds, Markdown/HTML/text files, and PDFs into **EPUB 2.0.1** ebooks and **600×800 px (16-level grayscale) E Ink PDFs** optimized for **Sony Reader PRS-350 / PRS-650 / PRS-T1 / PRS-T2**.

---

## Compatible Sony Reader Models

All four models share the exact same **600×800 px** resolution, **16-level grayscale E Ink Pearl** display, and **EPUB 2.0.1 (Adobe RMSDK)** rendering engine, so generated files work natively across all of them:

| Model | Screen | Resolution & Grayscale | Supported Formats |
| :--- | :--- | :--- | :--- |
| **PRS-350** (Pocket Edition, 2010) | 5-inch E Ink Pearl | 600×800 px, 16-level grayscale | EPUB 2.0.1, PDF |
| **PRS-650** (Touch Edition, 2010) | 6-inch E Ink Pearl | 600×800 px, 16-level grayscale | EPUB 2.0.1, PDF |
| **PRS-T1** (Wi-Fi, 2011) | 6-inch E Ink Pearl | 600×800 px, 16-level grayscale | EPUB 2.0.1, PDF |
| **PRS-T2** (Wi-Fi, 2012) | 6-inch E Ink Pearl | 600×800 px, 16-level grayscale | EPUB 2.0.1, PDF |

---

## Supported Inputs & Output Matrix

| Input Source | Command | Output Format | Key Optimizations |
| :--- | :--- | :--- | :--- |
| **Blogs & Web Articles** (URL) | `web <urls...> -o out.epub` | Reflowable **EPUB 2.0.1** | Main-content extraction (`readability`), 16-gray images (`<= 560×720`), auto-split `< 180 KB` |
| **RSS / Atom Feeds** | `feed <feed_url> -o out.epub` | Multi-chapter **EPUB 2.0.1** | Bundles latest N posts (`--limit`), optional `--fetch-full` article scraping |
| **Markdown / HTML / TXT** | `web <files...> -o out.epub` | Reflowable **EPUB 2.0.1** | Strict XHTML 1.1, `toc.ncx`, `ZIP_STORED` mimetype, auto 600×800 grayscale cover |
| **Scanned / 2-Col / Vertical JP PDF** | `pdf <in.pdf> -o out.pdf --mode raster` | **600×800 16-gray PDF** | Auto margin crop, `--split 2col` / `vertical`, gamma/contrast boost, 16-level grayscale |
| **Digital Single-Column PDF** | `pdf <in.pdf> -o out.pdf --mode vector` | **Margin-cropped Vector PDF** | Updates PDF `CropBox` without rasterizing; keeps sharp vector fonts & tiny file size |
| **Text-Heavy Digital PDF** | `pdf <in.pdf> -o out.epub --mode epub` | Reflowable **EPUB 2.0.1** | Extracts text & images for resizable font reading on Sony Reader |
| **EPUB / PDF Validation** | `inspect <file>` | `PASS` / `WARN` / `FAIL` | Checks EPUB 2.0.1 structure, RMSDK 260 KB limit, image dimensions, PDF aspect ratio |

---

## Why Sony Reader Needs Dedicated Formatting

The classic **Sony Reader** lineup (`PRS-350 / 650 / T1 / T2`) remains great for distraction-free reading, but modern web pages, EPUB 3 files, and A4/Letter PDFs often break or become unreadable without pre-processing:

| Device Constraint | Problem with Standard Files | How `sony-reader-press` Solves It |
| :--- | :--- | :--- |
| **Adobe RMSDK (EPUB 2.0.1)** | EPUB 3, HTML5 tags (`<article>`, `<nav>`), CSS3 flexbox/grid cause layout failures | Outputs strict **EPUB 2.0.1** (`version="2.0"`, `toc.ncx`, XHTML 1.1, RMSDK-safe CSS) |
| **~260 KB Chapter Limit** | Long blog series or books crash or stall old RMSDK | Automatically splits chapters safely under **180 KB** at block boundaries |
| **600×800 / 16-Level Grayscale** | High-res color images waste RAM and dither poorly on E Ink | Resizes images to `<= 560×720`, enhances contrast, quantizes to **16 grayscale levels** |
| **5"–6" Screen & PDF Reflow** | A4/2-col PDFs have tiny text; on-device margin cut is slow on scans | Pre-crops white margins, splits `2col` / `vertical`, outputs exact **600×800** pages |
| **Japanese Text / Vertical Layout** | EPUB 2 RMSDK lacks EPUB 3 `vertical-rl`; non-JP firmware lacks CJK fonts | Supports `--embed-font` for EPUB 2; preserves vertical layout via `--mode raster` PDF |

---

## Quick Start & Installation

### 1. Zero-Clone One-Liner (`uvx`)

Requires only [`uv`](https://docs.astral.sh/uv/). Run directly from GitHub without cloning:

```bash
uvx --from git+https://github.com/Soynyuu/sony-reader-press sony-reader-press web "https://example.com/post" -o article.epub
```

### 2. As an Agent Skill (Antigravity / Claude Code / Codex / Cursor / Meta Muse / OpenAI dots)

Built on the open `SKILL.md` standard, it works across coding agents as well as persistent personal AI agents such as **Meta Muse** and **OpenAI dots**.

```bash
npx skills add Soynyuu/sony-reader-press
```

Or clone directly into your skills directory:

```bash
git clone https://github.com/Soynyuu/sony-reader-press.git ~/.agents/skills/sony-reader-press
```

#### Example Prompts for Your AI Agent

Once the skill is installed, just ask your AI agent in natural language:

- "Convert this blog post URL into an EPUB 2 file optimized for Sony Reader PRS-650."
- "Bundle the latest 5 posts from this RSS feed into a PRS-T1 ebook."
- "Crop margins and split this 2-column academic paper PDF for my PRS-350."
- "Convert this Markdown book into a Sony Reader EPUB and validate it with inspect."
- "Every morning, bundle the latest posts from my favorite RSS feeds into a Sony Reader EPUB."

### 3. Local CLI (`git clone` + `uv run`)

```bash
git clone https://github.com/Soynyuu/sony-reader-press.git
cd sony-reader-press
uv run scripts/sony_reader_press.py --help
```

---

## Usage Examples

### Convert Web Articles, Blogs, or Local Docs (`web`)

```bash
# Single blog post or web article -> EPUB 2.0.1
uv run scripts/sony_reader_press.py web "https://example.com/blog-post" -o article.epub

# Combine multiple URLs and local Markdown/HTML/TXT files into one ebook
uv run scripts/sony_reader_press.py web ch1.md ch2.md "https://example.com/ch3" \
  --title "Reading Collection" --author "Author Name" -o collection.epub

# Embed a custom .ttf/.otf font (recommended for CJK text on international firmware)
uv run scripts/sony_reader_press.py web article.md --embed-font /path/to/NotoSerifJP.ttf -o out.epub
```

### Convert RSS / Atom Feeds (`feed`)

```bash
# Bundle latest 10 posts from an RSS/Atom feed (fetching full article pages)
uv run scripts/sony_reader_press.py feed "https://example.com/rss" --limit 10 --fetch-full -o feed.epub
```

### Optimize PDFs for 600×800 E Ink (`pdf`)

```bash
# Scanned PDF or general PDF -> auto margin crop + 600x800 16-level grayscale PDF
uv run scripts/sony_reader_press.py pdf input.pdf -o output_prs.pdf

# 2-column academic paper -> split left/right columns (+ top/bottom)
uv run scripts/sony_reader_press.py pdf paper.pdf -o paper_prs.pdf --mode raster --split 2col

# Clean digital single-column PDF -> fast vector margin crop (sharp text, tiny file)
uv run scripts/sony_reader_press.py pdf clean.pdf -o clean_prs.pdf --mode vector

# Text-heavy PDF -> reflowable EPUB 2.0.1
uv run scripts/sony_reader_press.py pdf book.pdf -o book_prs.epub --mode epub
```

### Validate Output (`inspect`)

```bash
uv run scripts/sony_reader_press.py inspect article.epub
uv run scripts/sony_reader_press.py inspect output_prs.pdf
```

---

## FAQ

<details>
<summary><strong>Q: Why does sony-reader-press generate EPUB 2.0.1 instead of EPUB 3?</strong></summary>

Sony Reader `PRS-350 / PRS-650 / PRS-T1 / PRS-T2` run an older Adobe Reader Mobile SDK (RMSDK) designed for **EPUB 2.0.1**. EPUB 3 features such as HTML5 semantic tags, CSS3 flexbox/grid, and `nav.xhtml`-only navigation frequently fail or render improperly on the device. `sony-reader-press` generates strict EPUB 2.0.1 (`version="2.0"`, `toc.ncx`, XHTML 1.1, uncompressed `mimetype` first) so files open reliably.
</details>

<details>
<summary><strong>Q: How are Japanese fonts and vertical writing handled?</strong></summary>

- **Horizontal Japanese EPUB**: Japanese-market units include built-in Iwata Mincho fonts, so UTF-8 EPUB 2 files display Japanese out of the box. For international units without CJK fonts, pass `--embed-font /path/to/font.ttf`.
- **Vertical Japanese**: Because EPUB 2 RMSDK does not natively support EPUB 3 `writing-mode: vertical-rl`, vertical Japanese documents should be converted using `pdf --mode raster`, which renders pages into crisp 600×800 16-level grayscale PDFs.
</details>

<details>
<summary><strong>Q: How do I convert 2-column academic papers or scanned PDFs?</strong></summary>

Use `pdf --mode raster --split 2col` for 2-column papers, or `pdf --mode raster --split vertical` for tall single-column pages. `sony-reader-press` automatically detects and crops white margins, boosts gamma/contrast, and resizes each region to 600×800 in 16-level grayscale.
</details>

<details>
<summary><strong>Q: Do I need Calibre or a manual Python virtualenv?</strong></summary>

No. `sony_reader_press.py` uses PEP 723 inline script metadata and `pyproject.toml`, so `uvx` or `uv run` automatically resolves all permissive Python dependencies in an isolated cache without Calibre, `k2pdfopt`, or manual `pip install`.
</details>

<details>
<summary><strong>Q: How do I transfer generated files to PRS-350 / PRS-650 / PRS-T1 / PRS-T2?</strong></summary>

1. Connect the Sony Reader via USB.
2. Copy `.epub` or `.pdf` files into:
   - **PRS-350 / PRS-650**: `READER/database/media/books/` (or the root of `READER` / SD card).
   - **PRS-T1 / PRS-T2**: `READER/Sony_Reader/media/books/` (or the root of `READER` / microSD card).
3. Safely eject the volume (`diskutil eject /Volumes/READER` on macOS) and wait a few seconds for indexing.
</details>

---

## Repository Structure

```text
sony-reader-press/
├── SKILL.md                         # Agent Skill instructions & workflow
├── pyproject.toml                   # Packaging metadata for uvx one-liner execution
├── scripts/sony_reader_press.py     # Zero-setup PEP 723 CLI (web, feed, pdf, inspect)
├── references/sony-reader-specs.md  # PRS-350/650/T1/T2 specs, RMSDK & USB transfer guide
├── llms.txt                         # Machine-readable summary for AI crawlers & agents
├── README.md                        # English documentation
├── README.ja.md                     # Japanese documentation
└── LICENSE                          # MIT License
```

---

## Disclaimer & Trademarks

- **Unofficial Tool**: `sony-reader-press` is an independent, unofficial open-source project and is not affiliated with, endorsed by, or sponsored by Sony Corporation, E Ink Corporation, or Adobe Inc.
- **Trademarks**: "Sony", "Reader", "PRS-350", "PRS-650", "PRS-T1", "PRS-T2", "E Ink", and "Adobe" are trademarks or registered trademarks of their respective owners. Product names are used solely for compatibility description.
- **Copyright & Fair Use**: While this conversion tool is open-source, please ensure any converted web articles, blogs, or PDFs are used strictly within applicable copyright laws (such as personal/private use) and each site's terms of service. Do not redistribute converted third-party copyrighted works.

---

## License

[MIT](./LICENSE) — All Python dependencies (`httpx`, `beautifulsoup4`, `lxml`, `readability-lxml`, `markdown`, `Pillow`, `pypdf`, `pypdfium2`) use permissive open-source licenses (MIT / BSD / Apache-2.0).
