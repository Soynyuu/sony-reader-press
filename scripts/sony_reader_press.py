#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "httpx>=0.27",
#   "beautifulsoup4>=4.12",
#   "lxml>=5.0",
#   "lxml-html-clean>=0.2",
#   "readability-lxml>=0.8.1",
#   "markdown>=3.6",
#   "pillow>=10.0",
#   "pypdf>=5.0",
#   "pypdfium2>=4.30",
# ]
# ///
"""Thin PEP 723 entrypoint delegating to sony_reader_press.cli."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parent.parent / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from sony_reader_press.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
