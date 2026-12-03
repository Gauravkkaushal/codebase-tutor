#!/usr/bin/env python3
"""Codebase Tutor CLI launcher. Usage: python ct.py <command> [args]  (see `python ct.py -h`)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Windows consoles and pipes default to a legacy code page (cp1252), and printing arrows or
# Devanagari from reports then crashes with UnicodeEncodeError. Always speak UTF-8.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower().replace("-", "") != "utf8":
        _stream.reconfigure(encoding="utf-8", errors="replace")

from codebase_tutor.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
