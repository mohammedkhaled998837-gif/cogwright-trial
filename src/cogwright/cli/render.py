"""Formatting: the only place that decides what an answer looks like.

Renderers take records or payloads and write text or JSON. They never derive a
value; if a number appears here it came from the domain layer.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from typing import Any, TextIO


def emit_json(payload: Any, stream: TextIO) -> None:
    """One JSON document, sorted keys, newline-terminated."""
    json.dump(payload, stream, sort_keys=True, indent=2)
    stream.write("\n")


def emit_table(headers: Sequence[str], rows: Iterable[Sequence[str]], stream: TextIO) -> None:
    """A left-aligned text table, with no trailing spaces."""
    materialised = [[str(cell) for cell in row] for row in rows]
    widths = [len(header) for header in headers]
    for row in materialised:
        widths = [max(width, len(cell)) for width, cell in zip(widths, row, strict=True)]
    stream.write(_format_row(headers, widths) + "\n")
    stream.write("  ".join("-" * width for width in widths) + "\n")
    for row in materialised:
        stream.write(_format_row(row, widths) + "\n")


def _format_row(cells: Sequence[str], widths: Sequence[int]) -> str:
    padded = [cell.ljust(width) for cell, width in zip(cells, widths, strict=True)]
    return "  ".join(padded).rstrip()


def emit_lines(lines: Iterable[str], stream: TextIO) -> None:
    for line in lines:
        stream.write(line + "\n")
