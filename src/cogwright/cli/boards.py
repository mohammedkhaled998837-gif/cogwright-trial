"""One board, printed once.

Every report that lists a thing per row - a site, an account, a month - used to carry its
own little emitter: build the JSON shape, build the table, and refuse an empty result in
the same words. The three steps were identical every time and only the columns changed, so
they live here and a report describes its board instead of drawing it.

A board is a spec - the columns in the order a person reads them, and the words to refuse
an empty result in - and the rows are whatever the report's own type says they are. The
JSON keeps the whole row, including figures the table has no room for, because a caller
reading JSON wants the fields and not the printout.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, TextIO

from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.errors import NoResultError

#: A column is its heading and the key of the row it prints.
Column = tuple[str, str]


#: How one row of a board is built from the report's own type.
Build = Callable[[Any], Mapping[str, Any]]


@dataclass(frozen=True)
class Board:
    """What a report's list looks like: its columns, the row builder and the refusal.

    The builder lives with the columns because the two are the same decision - what a row of
    this board says - and keeping it here means no report type has to carry a printer method
    that only one board ever calls.
    """

    columns: tuple[Column, ...]
    empty: str
    build: Build


def emit_board(
    board: Board,
    rows: Sequence[Any],
    *,
    as_json: bool,
    stream: TextIO | None = None,
) -> None:
    """Print a board as JSON or as a table, and refuse an empty one in the report's words.

    The refusal belongs to the report because "no invoices in that window" and "nothing has
    been written off" are different facts, and one shared message would blur them.
    """
    out = sys.stdout if stream is None else stream
    built = [board.build(row) for row in rows]
    if as_json:
        emit_json([dict(row) for row in built], out)
    elif built:
        emit_table(
            [heading for heading, _ in board.columns],
            [[str(row[key]) for _, key in board.columns] for row in built],
            out,
        )
    if not rows:
        raise NoResultError(board.empty)


__all__ = ["Board", "Build", "Column", "emit_board"]
