"""Language parsers producing FileFacts."""
from __future__ import annotations

from .base import FileFacts


def parse_file(path: str, lang: str, text: str) -> FileFacts:
    if lang == "python":
        from .python_parser import parse_python
        return parse_python(path, text)
    if lang in ("javascript", "typescript", "tsx"):
        from .js_parser import parse_js
        return parse_js(path, lang, text)
    if lang == "go":
        from .go_java import parse_go
        return parse_go(path, text)
    if lang == "java":
        from .go_java import parse_java
        return parse_java(path, text)
    facts = FileFacts(parser="none")
    return facts
