"""Hardware constraints, formatting thresholds, and tag whitelists for Sony Reader."""

from __future__ import annotations

import re

# Sony Reader PRS-350 / PRS-650 / PRS-T1 / PRS-T2 display specifications
PRS650_WIDTH = 600
PRS650_HEIGHT = 800
PRS650_DPI = 167.0
# 255 / 15 = 17, snapping 8-bit grayscale to 16 evenly spaced E Ink Pearl levels.
EINK_GRAY_STEP = 17

# EPUB 2.0.1 / Adobe RMSDK constraints
EPUB_IMAGE_MAX_WIDTH = 560
EPUB_IMAGE_MAX_HEIGHT = 720
EPUB_IMAGE_CONTRAST = 1.1
CHAPTER_SPLIT_THRESHOLD_BYTES = 180 * 1024
RMSDK_CHAPTER_LIMIT_BYTES = 260 * 1024
CHAPTER_WRAPPER_OVERHEAD_BYTES = 1024

# PDF rendering, splitting, and inspection thresholds
VERTICAL_OVERLAP_RATIO = 0.05
COLUMN_OVERLAP_RATIO = 0.02
TALL_COLUMN_ASPECT_RATIO = 1.45
PDF_PORTRAIT_RATIO_RANGE = (0.68, 0.82)
PDF_LANDSCAPE_RATIO_RANGE = (1.22, 1.45)
PDF_LARGE_FILE_MB = 50.0

# Content extraction and HTTP fetching
HTML_READABILITY_MIN_CHARS = 8000
FEED_SHORT_BODY_THRESHOLD = 400
HTTP_TIMEOUT_SECONDS = 30.0
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)

INVALID_XML_RE = re.compile(r"[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD]")
JAPANESE_CHAR_RE = re.compile(r"[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]")

STRIP_TAGS = frozenset({
    "script",
    "style",
    "iframe",
    "form",
    "svg",
    "noscript",
    "button",
    "input",
    "select",
    "textarea",
    "video",
    "audio",
    "canvas",
    "object",
    "embed",
    "source",
    "track",
    "map",
    "area",
})

# HTML5 semantic containers that Adobe RMSDK (XHTML 1.1) does not recognize.
DIV_REPLACE_TAGS = frozenset({
    "article",
    "section",
    "main",
    "header",
    "footer",
    "aside",
    "figure",
    "figcaption",
    "nav",
    "details",
    "summary",
    "address",
    "hgroup",
    "search",
})

VOID_TAGS = frozenset({"br", "hr", "img"})

ALLOWED_TAGS = frozenset({
    "div",
    "p",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "ul",
    "ol",
    "li",
    "dl",
    "dt",
    "dd",
    "blockquote",
    "pre",
    "code",
    "em",
    "strong",
    "b",
    "i",
    "u",
    "s",
    "del",
    "sub",
    "sup",
    "small",
    "span",
    "a",
    "img",
    "br",
    "hr",
    "table",
    "thead",
    "tbody",
    "tfoot",
    "tr",
    "th",
    "td",
    "caption",
})

SYSTEM_CJK_FONTS = (
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/NotoSansJP-Regular.otf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
)
