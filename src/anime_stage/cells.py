"""Text measured in terminal cells: CJK characters and most emoji take two, accents none."""

from __future__ import annotations

import textwrap
import unicodedata
from typing import List


def char_width(char: str) -> int:
    if unicodedata.category(char) in ("Mn", "Me", "Cf", "Cc"):
        return 0
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def text_width(text: str) -> int:
    return len(text) if text.isascii() else sum(map(char_width, text))


def clip(text: str, width: int) -> str:
    """The start of `text` that fits into `width` cells."""
    if text.isascii():
        return text[: max(0, width)]
    used = 0
    for i, char in enumerate(text):
        used += char_width(char)
        if used > width:
            return text[:i]
    return text


def wrap(text: str, width: int) -> List[str]:
    """Lines of at most `width` cells (or one character). At least one line."""
    width = max(1, width)
    if text.isascii():
        return textwrap.wrap(text, width=width, break_long_words=True, break_on_hyphens=False) or [""]
    lines: List[str] = []
    line = ""
    for word in text.split():
        if line and text_width(line) + 1 + text_width(word) <= width:
            line += " " + word
            continue
        if line:
            lines.append(line)
        while text_width(word) > width:  # no spaces, as in Japanese
            part = clip(word, width) or word[0]
            lines.append(part)
            word = word[len(part):]
        line = word
    if line:
        lines.append(line)
    return lines or [""]
