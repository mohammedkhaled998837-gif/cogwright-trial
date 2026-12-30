"""Named statements: one place that turns a query into a method the reports can call.

Every report query is a statement, its parameters and the way it is read. The three
readers - all rows, the first row, one value - differ only in which of the database's
read methods they use, so they are built from one factory here instead of being copied
into each module that has queries.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

#: Which of the database's read methods a statement is read with.
Reader = str


def statement(
    sql: str, bind: Callable[..., tuple[object, ...]], doc: str, reader: Reader = "query"
) -> Callable[..., Any]:
    """A statement read by one of the database's read methods, with its own docstring."""

    def run(self: Any, *args: object, **params: object) -> Any:
        return getattr(self._database, reader)(sql, bind(*args, **params))

    run.__doc__ = doc
    return run


def windowed(
    sql: str,
    column: str,
    bind: Callable[..., tuple[str | None, str | None]],
    doc: str,
    reader: Reader = "query",
) -> Callable[..., Any]:
    """A statement read over an optional window, with the window clause built here.

    Every windowed report was carrying the same six lines that turn `since` and `until`
    into a WHERE fragment. The fragment is the shop's rule about what a window means, so
    it is written once, against the column the statement filters on.
    """

    def run(self: Any, *args: object, **params: object) -> Any:
        since, until = bind(*args, **params)
        clauses: list[str] = []
        values: list[str] = []
        if since is not None:
            clauses.append(f"{column} >= ?")
            values.append(since)
        if until is not None:
            clauses.append(f"{column} < ?")
            values.append(until)
        where = "" if not clauses else " WHERE " + " AND ".join(clauses)
        return getattr(self._database, reader)(sql.format(where=where), tuple(values))

    run.__doc__ = doc
    return run


def statement_one(
    sql: str, bind: Callable[..., tuple[object, ...]], doc: str
) -> Callable[..., sqlite3.Row | None]:
    """A named statement read for its first row, or ``None``."""
    return statement(sql, bind, doc, reader="query_one")


def statement_scalar(
    sql: str, bind: Callable[..., tuple[object, ...]], doc: str
) -> Callable[..., Any]:
    """A named statement read for one value."""
    return statement(sql, bind, doc, reader="scalar")
