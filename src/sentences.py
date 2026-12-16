"""Split a posting into numbered sentences. Code decides the units; the LLM only tags them.

The text is cut to the same 12,000 characters the LLM sees. Units are the lines of the
text (paragraphs, list items, headings), and long lines are split further at sentence ends. Splitting happens
only at whitespace, so every unit is a verbatim piece of the posting.
"""

from __future__ import annotations

import re

MAX_DESCRIPTION_CHARS = 12_000
MAX_UNITS = 200
MIN_UNIT_CHARS = 3

# A sentence ends with . ! or ? followed by whitespace and an upper-case letter, a digit or a bullet.
_BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ0-9•\-–])")


def split_units(description_text: str) -> list[str]:
    text = description_text[:MAX_DESCRIPTION_CHARS]
    units = [u.strip() for line in text.split("\n") for u in _BOUNDARY.split(line)]
    return [u for u in units if len(u) >= MIN_UNIT_CHARS][:MAX_UNITS]


def numbered(units: list[str]) -> str:
    return "\n".join(f"[{i}] {u}" for i, u in enumerate(units, 1))
