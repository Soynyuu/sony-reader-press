# prs650-press

**Sony Reader PRS-650**（6インチ E Ink Pearl / 600×800px / 16階調グレースケール）向けに、ブログ・Webサイト・RSS/Atomフィード・Markdown/HTML/テキスト・PDFを最適化変換する Agent Skill & CLI ツールです。

An Agent Skill & standalone CLI tool that converts blogs, websites, RSS/Atom feeds, Markdown/HTML/text files, and PDFs into **Sony Reader PRS-650**–optimized **EPUB 2.0.1** and **6-inch E Ink PDFs**.

---

## Why `prs650-press`?

2010年発売の **Sony Reader PRS-650** は現在でも非常に見やすい E Ink 名機ですが、現代のWeb記事やEPUB 3、A4サイズのPDFをそのまま入れると以下の問題が起きます。

- **EPUB 3 非対応**: 搭載されている Adobe RMSDK は **EPUB 2.0.1** ベースのため、EPUB 3 や HTML5 セマンティックタグ、CSS3、大きすぎるチャプター（260KB超）で表示崩れや読み込みエラーが起きやすい。
- **600×800 / 16階調グレースケール**: 巨大なカラー画像はメモリを圧迫し、E Ink 上でディザリングが粗くなる。
- **A4/レターサイズPDF**: 余白の多いPDFは6インチ画面では文字が極小になり、端末側の余白カット機能はスキャンノイズに弱く動作も重くなりがち。

`prs650-press` はこれらをすべて自動処理し、PRS-650 で快適に読めるデータを生成・検証します。

---

## Installation

### As an Agent Skill (Claude Code / Antigravity / Codex / etc.)

```bash
npx skills add Soynyuu/prs650-press
```

Or clone directly into your skills directory:

```bash
git clone https://github.com/Soynyuu/prs650-press.git ~/.agents/skills/prs650-press
```

### Requirements

- [`uv`](https://docs.astral.sh/uv/) (Python 3.11+ and all dependencies are resolved automatically via PEP 723 inline script metadata — no manual `pip install` needed).

---

## CLI Usage

```bash
# 1. ブログ記事・Webサイトを EPUB 2.0.1 に変換
uv run scripts/prs650_press.py web "https://example.com/blog-post" -o article.epub

# 複数のURLやローカルファイル（Markdown / HTML / TXT）を1冊にまとめる
uv run scripts/prs650_press.py web ch1.md ch2.md "https://example.com/ch3" \
  --title "技術記事まとめ" --author "Author" -o collection.epub

# 2. RSS / Atom フィードから最新10記事をまとめて EPUB 化
uv run scripts/prs650_press.py feed "https://example.com/feed.xml" --limit 10 -o feed.epub

# 3. PDF を PRS-650（600×800・16階調グレースケール・余白自動カット）向けに最適化
uv run scripts/prs650_press.py pdf input.pdf -o output_prs650.pdf

# 2段組論文を左右分割して 600×800 化
uv run scripts/prs650_press.py pdf paper.pdf -o paper_prs650.pdf --mode raster --split 2col

# ベクターのまま余白だけトリミング（軽量・文字くっきり）
uv run scripts/prs650_press.py pdf clean.pdf -o clean_prs650.pdf --mode vector

# PDF からテキストを抽出してリフロー対応 EPUB 2.0.1 に変換
uv run scripts/prs650_press.py pdf book.pdf -o book_prs650.epub --mode epub

# 4. 生成した EPUB / PDF が PRS-650 互換か検証
uv run scripts/prs650_press.py inspect article.epub
```

---

## Transfer to PRS-650

1. PRS-650 を USB で接続する
2. `READER/database/media/books/`（または `READER` / SDカードのルート）に `.epub` / `.pdf` をコピーする
3. 安全に取り外す（`diskutil eject /Volumes/READER`）

---

## License

[MIT](./LICENSE)
