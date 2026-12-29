# prs650-press

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![uv](https://img.shields.io/badge/uv-zero--setup-purple.svg)](https://docs.astral.sh/uv/)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-skills.sh-green.svg)](./SKILL.md)

**`prs650-press`** is an open-source **Agent Skill** and **zero-setup Python CLI** that converts blogs, websites, RSS/Atom feeds, Markdown/HTML/text files, and PDFs into **EPUB 2.0.1** ebooks and **600×800 px (16-level grayscale) E Ink PDFs** optimized for **Sony Reader PRS-650** and compatible models (**PRS-350 / PRS-T1 / PRS-T2**).

**`prs650-press`** は、**Sony Reader PRS-350 / PRS-650 / PRS-T1 / PRS-T2**（共通仕様：600×800px / 16階調グレースケール E Ink Pearl / EPUB 2.0.1・Adobe RMSDK）向けに、ブログ・Webサイト・RSS/Atomフィード・Markdown・HTML・テキスト・自炊/論文PDFを最適化変換・検証する **Agent Skill 兼 スタンドアロン CLI ツール**です。

---

## Compatible Sony Reader Models / 対応機種

All four models share the exact same **600×800 px** resolution, **16-level grayscale E Ink Pearl** display, and **EPUB 2.0.1 (Adobe RMSDK)** rendering engine, so generated files work natively across all of them:

| Model | Screen | Resolution & Grayscale | Formats |
| :--- | :--- | :--- | :--- |
| **PRS-350** (Pocket Edition, 2010) | 5-inch E Ink Pearl | 600×800 px, 16-level grayscale | EPUB 2.0.1, PDF |
| **PRS-650** (Touch Edition, 2010) | 6-inch E Ink Pearl | 600×800 px, 16-level grayscale | EPUB 2.0.1, PDF |
| **PRS-T1** (Wi-Fi, 2011) | 6-inch E Ink Pearl | 600×800 px, 16-level grayscale | EPUB 2.0.1, PDF |
| **PRS-T2** (Wi-Fi, 2012) | 6-inch E Ink Pearl | 600×800 px, 16-level grayscale | EPUB 2.0.1, PDF |

---

## Supported Inputs & Output Matrix

| Input Source / 入力ソース | Command | Output Format / 出力形式 | Key Optimizations / 主な最適化 |
| :--- | :--- | :--- | :--- |
| **Blogs & Web Articles** (URL) | `web <urls...> -o out.epub` | Reflowable **EPUB 2.0.1** | Main-content extraction (`readability`), 16-gray images (`<= 560×720`), auto-split `< 180 KB` |
| **RSS / Atom Feeds** | `feed <feed_url> -o out.epub` | Multi-chapter **EPUB 2.0.1** | Bundles latest N posts (`--limit`), optional `--fetch-full` article scraping |
| **Markdown / HTML / TXT** | `web <files...> -o out.epub` | Reflowable **EPUB 2.0.1** | Strict XHTML 1.1, `toc.ncx`, `ZIP_STORED` mimetype, auto 600×800 grayscale cover |
| **Scanned / 2-Col / Vertical JP PDF** | `pdf <in.pdf> -o out.pdf --mode raster` | **600×800 16-gray PDF** | Auto margin crop, `--split 2col` / `vertical`, gamma/contrast boost, 16-level grayscale |
| **Digital Single-Column PDF** | `pdf <in.pdf> -o out.pdf --mode vector` | **Margin-cropped Vector PDF** | Updates PDF `CropBox` without rasterizing; keeps sharp vector fonts & tiny file size |
| **Text-Heavy Digital PDF** | `pdf <in.pdf> -o out.epub --mode epub` | Reflowable **EPUB 2.0.1** | Extracts text & images for resizable font reading on PRS-650 |
| **EPUB / PDF Validation** | `inspect <file>` | `PASS` / `WARN` / `FAIL` | Checks EPUB 2.0.1 structure, RMSDK 260 KB limit, image dimensions, PDF aspect ratio |

---

## Why PRS-650 Needs Dedicated Formatting

The **Sony Reader Touch Edition (PRS-650, 2010)** remains a beloved E Ink reader, but modern web pages, EPUB 3 files, and A4/Letter PDFs often break or become unreadable without pre-processing:

| PRS-650 Constraint | Problem with Standard Files | How `prs650-press` Solves It |
| :--- | :--- | :--- |
| **Adobe RMSDK (EPUB 2.0.1)** | EPUB 3, HTML5 tags (`<article>`, `<nav>`), CSS3 flexbox/grid cause layout failures | Outputs strict **EPUB 2.0.1** (`version="2.0"`, `toc.ncx`, XHTML 1.1, RMSDK-safe CSS) |
| **~260 KB Chapter Limit** | Long blog series or books crash or stall old RMSDK | Automatically splits chapters safely under **180 KB** at block boundaries |
| **600×800 / 16-Level Grayscale** | High-res color images waste RAM and dither poorly on E Ink | Resizes images to `<= 560×720`, enhances contrast, quantizes to **16 grayscale levels** |
| **6-inch Screen & PDF Reflow** | A4/2-col PDFs have tiny text; on-device margin cut is slow on scans | Pre-crops white margins, splits `2col` / `vertical`, outputs exact **600×800** pages |
| **Japanese Text / 縦書き** | EPUB 2 RMSDK lacks EPUB 3 `vertical-rl`; non-JP firmware lacks CJK fonts | Supports `--embed-font` for EPUB 2; preserves vertical Japanese via `--mode raster` PDF |

---

## Quick Start & Installation

### 1. As an Agent Skill (Antigravity / Claude Code / Codex / Cursor)

```bash
npx skills add Soynyuu/prs650-press
```

Or clone directly into your skills directory:

```bash
git clone https://github.com/Soynyuu/prs650-press.git ~/.agents/skills/prs650-press
```

### 2. As a Standalone CLI (Zero-Setup via `uv`)

Requires only [`uv`](https://docs.astral.sh/uv/) (Python 3.11+ and all dependencies are resolved automatically from PEP 723 inline metadata — no manual `venv` or `pip install` needed).

```bash
git clone https://github.com/Soynyuu/prs650-press.git
cd prs650-press
uv run scripts/prs650_press.py --help
```

---

## Usage Examples

### Convert Web Articles, Blogs, or Local Docs (`web`)

```bash
# Single blog post or web article -> EPUB 2.0.1
uv run scripts/prs650_press.py web "https://example.com/blog-post" -o article.epub

# Combine multiple URLs and local Markdown/HTML/TXT files into one ebook
uv run scripts/prs650_press.py web ch1.md ch2.md "https://example.com/ch3" \
  --title "Reading Collection" --author "Author Name" -o collection.epub

# Embed a custom .ttf/.otf font (recommended for Japanese on international firmware)
uv run scripts/prs650_press.py web article.md --embed-font /path/to/NotoSerifJP.ttf -o out.epub
```

### Convert RSS / Atom Feeds (`feed`)

```bash
# Bundle latest 10 posts from an RSS/Atom feed (fetching full article pages)
uv run scripts/prs650_press.py feed "https://example.com/rss" --limit 10 --fetch-full -o feed.epub
```

### Optimize PDFs for 6-inch E Ink (`pdf`)

```bash
# Scanned PDF or general PDF -> auto margin crop + 600x800 16-level grayscale PDF
uv run scripts/prs650_press.py pdf input.pdf -o output_prs650.pdf

# 2-column academic paper -> split left/right columns (+ top/bottom)
uv run scripts/prs650_press.py pdf paper.pdf -o paper_prs650.pdf --mode raster --split 2col

# Clean digital single-column PDF -> fast vector margin crop (sharp text, tiny file)
uv run scripts/prs650_press.py pdf clean.pdf -o clean_prs650.pdf --mode vector

# Text-heavy PDF -> reflowable EPUB 2.0.1
uv run scripts/prs650_press.py pdf book.pdf -o book_prs650.epub --mode epub
```

### Validate Output (`inspect`)

```bash
uv run scripts/prs650_press.py inspect article.epub
uv run scripts/prs650_press.py inspect output_prs650.pdf
```

---

## FAQ / よくある質問

<details>
<summary><strong>Q: Why does prs650-press generate EPUB 2.0.1 instead of EPUB 3?</strong></summary>

The Sony Reader PRS-650 (2010) runs an older Adobe Reader Mobile SDK (RMSDK) designed for **EPUB 2.0.1**. EPUB 3 features such as HTML5 semantic tags, CSS3 flexbox/grid, and `nav.xhtml`-only navigation frequently fail or render improperly on the device. `prs650-press` generates strict EPUB 2.0.1 (`version="2.0"`, `toc.ncx`, XHTML 1.1, uncompressed `mimetype` first) so files open reliably.
</details>

<details>
<summary><strong>Q: How are Japanese fonts and vertical writing (縦書き) handled?</strong></summary>

- **Horizontal Japanese EPUB**: Japanese-market PRS-650 units include built-in Iwata Mincho fonts, so UTF-8 EPUB 2 files display Japanese out of the box. For international PRS-650 units without CJK fonts, pass `--embed-font /path/to/font.ttf`.
- **Vertical Japanese (縦書き)**: Because EPUB 2 RMSDK does not natively support EPUB 3 `writing-mode: vertical-rl`, vertical Japanese documents should be converted using `pdf --mode raster`, which renders pages into crisp 600×800 16-level grayscale PDFs.
</details>

<details>
<summary><strong>Q: How do I convert 2-column academic papers or scanned PDFs (自炊PDF)?</strong></summary>

Use `pdf --mode raster --split 2col` for 2-column papers, or `pdf --mode raster --split vertical` for tall single-column pages. `prs650-press` automatically detects and crops white margins, boosts gamma/contrast, and resizes each region to 600×800 in 16-level grayscale.
</details>

<details>
<summary><strong>Q: Do I need Calibre or a manual Python virtualenv?</strong></summary>

No. `prs650_press.py` uses PEP 723 inline script metadata, so `uv run scripts/prs650_press.py ...` automatically resolves all pure/permissive Python dependencies in an isolated cache without Calibre, `k2pdfopt`, or manual `pip install`.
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
prs650-press/
├── SKILL.md                   # Agent Skill instructions & workflow
├── scripts/prs650_press.py    # Zero-setup PEP 723 CLI (web, feed, pdf, inspect)
├── references/prs650-specs.md # PRS-650 hardware, RMSDK, and USB transfer guide
├── llms.txt                   # Machine-readable summary for AI crawlers & agents
├── README.md
└── LICENSE                    # MIT License
```

---

## Disclaimer & Trademarks / 免責事項・著作権・商標

- **非公式プロジェクト / Unofficial Tool**: `prs650-press` is an independent, unofficial open-source project and is not affiliated with, endorsed by, or sponsored by Sony Corporation, E Ink Corporation, or Adobe Inc.
- **商標 / Trademarks**: "Sony", "Reader", "PRS-350", "PRS-650", "PRS-T1", "PRS-T2", "E Ink", and "Adobe" are trademarks or registered trademarks of their respective owners. Product names are used solely for compatibility description.
- **著作権・利用上の注意 / Copyright & Fair Use**: 変換ツール自体はオープンソースですが、Web記事・ブログ・PDF等の変換データは著作権法（私的利用の範囲）および各サイトの利用規約を遵守してご利用ください。第三者の著作物を変換したファイルの再配布は行わないでください。

---

## License

[MIT](./LICENSE) — All Python dependencies (`httpx`, `beautifulsoup4`, `lxml`, `readability-lxml`, `markdown`, `Pillow`, `pypdf`, `pypdfium2`) use permissive open-source licenses (MIT / BSD / Apache-2.0).
