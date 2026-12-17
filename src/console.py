"""Terminal output: readable run logs. Presentation only; no pipeline logic lives here.

Colour is used only when stdout is a real terminal; NO_COLOR=1 or TERM=dumb turn it off,
so tests, pipes and saved evidence get plain text.
"""

from __future__ import annotations

import os
import sys

WIDTH = 78
OK, FAIL, NOTE = "✓", "✗", "!"


def _colour_on() -> bool:
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"


def _paint(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _colour_on() else text


def bold(text: str) -> str:
    return _paint("1", text)


def dim(text: str) -> str:
    return _paint("2", text)


def green(text: str) -> str:
    return _paint("32", text)


def yellow(text: str) -> str:
    return _paint("33", text)


def red(text: str) -> str:
    return _paint("31", text)


def cyan(text: str) -> str:
    return _paint("36", text)


LABEL_COLOURS = {"clear": green, "some details": yellow, "vague": red}


def title(text: str) -> str:
    """A section heading: ── Text ─────────"""
    return "\n" + bold(cyan(f"── {text} " + "─" * max(3, WIDTH - len(text) - 4)))


def field(name: str, value: str) -> str:
    """An aligned 'name   value' line."""
    return f"  {dim(f'{name:<14}')}{value}"


def label(text: str, width: int = 12) -> str:
    """A coloured label, padded before colouring so columns stay aligned."""
    return LABEL_COLOURS.get(text, str)(f"{text:<{width}}")


def error_lines(code: str, message: str, job_id: str | None = None, field_name: str | None = None, indent: int = 2) -> list[str]:
    """✗ CODE  job …, field …  then the message on its own line."""
    pad = " " * indent
    where = " · ".join(part for part in (f"job {job_id}" if job_id else "", f"field '{field_name}'" if field_name else "") if part)
    head = f"{pad}{red(FAIL)} {red(bold(code))}" + (f"  {dim(where)}" if where else "")
    return [head, f"{pad}  {message}"]


def ok_line(text: str) -> str:
    return f"  {green(OK)} {bold(text)}"


def note_line(text: str) -> str:
    return f"  {yellow(NOTE)} {bold(text)}"


def fail_line(text: str) -> str:
    return f"  {red(FAIL)} {red(bold(text))}"
