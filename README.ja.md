# sony-reader-press

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)](./LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![uv](https://img.shields.io/badge/uv-zero--setup-purple.svg)](https://docs.astral.sh/uv/)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-skills.sh-green.svg)](./SKILL.md)

[English](./README.md) | **日本語**

**`sony-reader-press`** は、**Sony Reader（PRS-350 / PRS-650 / PRS-T1 / PRS-T2）** 向けに、ブログ・Webサイト・RSS/Atomフィード・Markdown・HTML・テキスト・自炊や論文のPDFを最適化変換する **Agent Skill 兼 スタンドアロン CLI ツール**です。

600×800px・16階調グレースケールの E Ink 画面と、端末内蔵の Adobe RMSDK（EPUB 2.0.1）に合わせて、読みやすく壊れない電子書籍データ（EPUB 2.0.1 / 最適化 PDF）を自動生成・検証します。

---

## 対応機種

以下の4機種はいずれも **600×800px**・**16階調グレースケール E Ink Pearl**・**EPUB 2.0.1（Adobe RMSDK）** という共通仕様のため、生成したファイルをそのまま快適に読めます。

| 機種名 | 画面サイズ | 解像度・階調 | 対応フォーマット |
| :--- | :--- | :--- | :--- |
| **PRS-350** (Pocket Edition, 2010) | 5インチ E Ink Pearl | 600×800 px / 16階調グレースケール | EPUB 2.0.1, PDF |
| **PRS-650** (Touch Edition, 2010) | 6インチ E Ink Pearl | 600×800 px / 16階調グレースケール | EPUB 2.0.1, PDF |
| **PRS-T1** (Wi-Fi, 2011) | 6インチ E Ink Pearl | 600×800 px / 16階調グレースケール | EPUB 2.0.1, PDF |
| **PRS-T2** (Wi-Fi, 2012) | 6インチ E Ink Pearl | 600×800 px / 16階調グレースケール | EPUB 2.0.1, PDF |

---

## 入力ソースと出力形式

| 入力ソース | コマンド | 出力形式 | 主な最適化処理 |
| :--- | :--- | :--- | :--- |
| **ブログ・Web記事** (URL) | `web <urls...> -o out.epub` | リフロー型 **EPUB 2.0.1** | 本文抽出（`readability`）、画像16階調化（最大 560×720）、チャプター自動分割（180KB未満） |
| **RSS / Atom フィード** | `feed <feed_url> -o out.epub` | 複数章 **EPUB 2.0.1** | 最新N記事を1冊にまとめ（`--limit`）、`--fetch-full` で元記事全文を取得可能 |
| **Markdown / HTML / テキスト** | `web <files...> -o out.epub` | リフロー型 **EPUB 2.0.1** | 厳密な XHTML 1.1、`toc.ncx`、非圧縮先頭 `mimetype`、600×800 モノクロ表紙を自動生成 |
| **自炊・2段組・縦書きPDF** | `pdf <in.pdf> -o out.pdf --mode raster` | **600×800 16階調 PDF** | 余白の自動トリミング、`--split 2col` / `vertical` 分割、ガンマ・コントラスト補正 |
| **デジタル単段組PDF** | `pdf <in.pdf> -o out.pdf --mode vector` | **余白カット済みベクターPDF** | 画像化せず `CropBox` のみ調整し、文字の鮮明さと軽量なファイルサイズを維持 |
| **テキスト中心のPDF** | `pdf <in.pdf> -o out.epub --mode epub` | リフロー型 **EPUB 2.0.1** | テキスト・画像を抽出し、端末側で文字サイズを変更できる EPUB 2 に変換 |
| **互換性チェック** | `inspect <file>` | `PASS` / `WARN` / `FAIL` | EPUB 2.0.1 構造、RMSDK 260KB 上限、画像サイズ、PDF アスペクト比を検証 |

---

## なぜ Sony Reader 専用の最適化が必要なのか

2010〜2012年発売の Sony Reader 名機シリーズは今でも目に優しく読みやすい端末ですが、現代のWebページや EPUB 3、A4サイズの PDF をそのまま入れると表示崩れや読み込みエラーが起きがちです。

| 端末側の制約 | 通常のデータを入れた場合の問題 | `sony-reader-press` の解決策 |
| :--- | :--- | :--- |
| **Adobe RMSDK (EPUB 2.0.1)** | EPUB 3、HTML5 タグ（`<article>`, `<nav>`）、CSS3 でレイアウトが崩れる | 厳密な **EPUB 2.0.1**（`version="2.0"`, `toc.ncx`, XHTML 1.1）を出力 |
| **チャプター約 260KB 上限** | 長文記事や連載まとめで動作が重くなったりエラーになる | ブロック境界で **180KB 未満** に自動分割 |
| **600×800 / 16階調グレースケール** | 高解像度カラー画像がメモリを圧迫し、E Ink で粗くなる | 最大 `560×720` に縮小し、コントラスト強調＋**16階調グレースケール化** |
| **5〜6インチ画面と PDF** | A4・2段組PDFは文字が極小になり、端末の余白カットは遅い | 事前に余白を自動カットし、`2col` / `vertical` 分割で **600×800** 化 |
| **日本語・縦書き** | EPUB 2 の RMSDK は `vertical-rl` 非対応、海外版は日本語フォントなし | `--embed-font` でフォント埋め込み対応。縦書きPDFは `--mode raster` でそのまま描画 |

---

## クイックスタート＆インストール

### 1. クローン不要のワンライナー実行（`uvx`）

[`uv`](https://docs.astral.sh/uv/) だけ入っていれば、`git clone` なしで GitHub から直接実行できます。

```bash
uvx --from git+https://github.com/Soynyuu/sony-reader-press sony-reader-press web "https://example.com/post" -o article.epub
```

### 2. Agent Skill として導入（Antigravity / Claude Code / Codex / Cursor / Meta Muse / OpenAI dots）

オープン標準の `SKILL.md` 形式のため、コーディングエージェントだけでなく **Meta Muse** や **OpenAI dots** など `SKILL.md` 対応のパーソナル AI エージェントでも活用できます。

```bash
npx skills add Soynyuu/sony-reader-press
```

手動でスキルディレクトリに配置する場合：

```bash
git clone https://github.com/Soynyuu/sony-reader-press.git ~/.agents/skills/sony-reader-press
```

#### AI エージェントへの頼み方例

スキルを導入したら、AI エージェントに自然な日本語でそのまま頼めます。

- 「この記事（URL）を Sony Reader PRS-650 で読める EPUB にして」
- 「このブログの RSS フィードから最新5記事をまとめて PRS-T1 用の電子書籍にして」
- 「この2段組の論文 PDF を PRS-350 / PRS-T2 向けに余白カット＆左右分割して」
- 「この Markdown ファイルを Sony Reader 用の EPUB 2 に変換して検証して」
- 「毎朝お気に入りブログの RSS フィードから最新記事をまとめて Sony Reader 用 EPUB を作っておいて」

### 3. ローカル CLI として使う（`git clone` + `uv run`）

```bash
git clone https://github.com/Soynyuu/sony-reader-press.git
cd sony-reader-press
uv run scripts/sony_reader_press.py --help
```

---

## CLI 使い方サンプル

### Web 記事・ブログ・ローカル文書の変換（`web`）

```bash
# ブログ記事や Web ページを EPUB 2.0.1 に変換
uv run scripts/sony_reader_press.py web "https://example.com/blog-post" -o article.epub

# 複数の URL やローカルファイル（Markdown / HTML / TXT）を1冊にまとめる
uv run scripts/sony_reader_press.py web ch1.md ch2.md "https://example.com/ch3" \
  --title "技術記事まとめ" --author "Author Name" -o collection.epub

# フォントを埋め込む（海外版ファームウェアで日本語を読む場合など）
uv run scripts/sony_reader_press.py web article.md --embed-font /path/to/NotoSerifJP.ttf -o out.epub
```

### RSS / Atom フィードの変換（`feed`）

```bash
# フィードから最新10記事の全文を取得して1冊の EPUB にまとめる
uv run scripts/sony_reader_press.py feed "https://example.com/rss" --limit 10 --fetch-full -o feed.epub
```

### PDF の最適化（`pdf`）

```bash
# スキャンPDF・一般PDFを自動余白カット＆600x800・16階調グレースケールPDF化
uv run scripts/sony_reader_press.py pdf input.pdf -o output_prs.pdf

# 2段組論文を左右分割して 600x800 化
uv run scripts/sony_reader_press.py pdf paper.pdf -o paper_prs.pdf --mode raster --split 2col

# デジタル単段組PDFをベクターのまま余白だけトリミング（軽量・文字くっきり）
uv run scripts/sony_reader_press.py pdf clean.pdf -o clean_prs.pdf --mode vector

# テキスト中心のPDFをリフロー対応 EPUB 2.0.1 に変換
uv run scripts/sony_reader_press.py pdf book.pdf -o book_prs.epub --mode epub
```

### 互換性チェック（`inspect`）

```bash
uv run scripts/sony_reader_press.py inspect article.epub
uv run scripts/sony_reader_press.py inspect output_prs.pdf
```

---

## よくある質問（FAQ）

<details>
<summary><strong>Q. なぜ EPUB 3 ではなく EPUB 2.0.1 を生成するのですか？</strong></summary>

Sony Reader（PRS-350 / PRS-650 / PRS-T1 / PRS-T2）に搭載されている Adobe RMSDK は **EPUB 2.0.1** ベースです。現代の EPUB 3（HTML5 タグや CSS3、`nav.xhtml` のみの目次）は端末で開けなかったりレイアウトが崩れたりするため、厳密な EPUB 2.0.1（`version="2.0"`、`toc.ncx`、XHTML 1.1、非圧縮先頭 `mimetype`）を生成しています。
</details>

<details>
<summary><strong>Q. 日本語フォントや縦書きはどう扱われますか？</strong></summary>

- **横書き EPUB**: 日本国内向けの Sony Reader にはイワタ明朝フォントが内蔵されているため、フォント埋め込みなしでも UTF-8 の日本語 EPUB 2 をそのまま表示できます。海外版端末で日本語を表示したい場合は `--embed-font /path/to/font.ttf` でフォントを埋め込めます。
- **縦書き**: EPUB 2 の RMSDK は EPUB 3 の `writing-mode: vertical-rl` に非対応のため、縦書き文書や縦書きPDFは `pdf --mode raster` で 600×800・16階調の PDF として出力するのがおすすめです。
</details>

<details>
<summary><strong>Q. 2段組の論文や自炊PDFはどう変換すればいいですか？</strong></summary>

2段組論文は `pdf --mode raster --split 2col`、縦長の単段組PDFは `--split vertical` を指定してください。白い余白を自動カットし、見やすいガンマ・コントラストに補正した上で 600×800 ピクセルに収めます。
</details>

<details>
<summary><strong>Q. Calibre や Python 仮想環境の手動構築は必要ですか？</strong></summary>

不要です。`uvx` または `uv run` が `pyproject.toml` / PEP 723 メタデータから必要なライブラリを隔離キャッシュに自動解決して実行するため、Calibre や `k2pdfopt` の事前インストールは要りません。
</details>

<details>
<summary><strong>Q. PRS-350 / PRS-650 / PRS-T1 / PRS-T2 への転送方法は？</strong></summary>

1. Sony Reader を USB で接続します。
2. 機種に応じて以下のフォルダに `.epub` または `.pdf` をコピーします。
   - **PRS-350 / PRS-650**: `READER/database/media/books/`（または `READER` / SDカードのルート）
   - **PRS-T1 / PRS-T2**: `READER/Sony_Reader/media/books/`（または `READER` / microSDカードのルート）
3. 安全に取り外し（macOS なら `diskutil eject /Volumes/READER`）、数秒待てば本体に認識されます。
</details>

---

## リポジトリ構成

```text
sony-reader-press/
├── SKILL.md                         # Agent Skill 定義・手順書
├── pyproject.toml                   # uvx ワンライナー実行用パッケージ定義
├── scripts/sony_reader_press.py     # PEP 723 対応スタンドアロン CLI
├── references/sony-reader-specs.md  # PRS-350/650/T1/T2 仕様・RMSDK・USB転送ガイド
├── llms.txt                         # AI クローラ・エージェント向け要約ファイル
├── README.md                        # 英語ドキュメント
├── README.ja.md                     # 日本語ドキュメント（本ファイル）
└── LICENSE                          # MIT ライセンス
```

---

## 免責事項・著作権・商標

- **非公式プロジェクト**: `sony-reader-press` は個人開発の非公式オープンソースツールであり、ソニー株式会社、E Ink Corporation、Adobe Inc. とは一切関係ありません。
- **商標について**: 「Sony」「Reader」「PRS-350」「PRS-650」「PRS-T1」「PRS-T2」「E Ink」「Adobe」は各社の商標または登録商標です。本リポジトリでは対応機種の説明目的にのみ記載しています。
- **著作権と利用上の注意**: 変換ツール自体はオープンソースですが、Web記事・ブログ・PDF等の変換データは著作権法（私的利用の範囲）および各サイトの利用規約を遵守してご利用ください。第三者の著作物を変換したファイルの再配布は行わないでください。

---

## ライセンス

[MIT](./LICENSE) — 依存するすべての Python ライブラリ（`httpx`, `beautifulsoup4`, `lxml`, `readability-lxml`, `markdown`, `Pillow`, `pypdf`, `pypdfium2`）は、MIT / BSD / Apache-2.0 の許容的オープンソースライセンスを採用しています。
