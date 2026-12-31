"""Exports: one statement per entity, values already rendered for a spreadsheet.

The columns are declared once, here, so the CSV header and the query cannot drift
apart. Money leaves as a fixed-point decimal and hours as a decimal, because a
spreadsheet has no concept of a minor unit.
"""

from __future__ import annotations

from cogwright.specs.calendar import report_cutoff_before
from cogwright.specs.clock import Clock, SystemClock, day_of
from cogwright.specs.money import Money
from cogwright.store.database import Database
from cogwright.store.export_columns import _QUERIES, EXPORT_COLUMNS
from cogwright.store.export_money import MONEY_QUERIES
from cogwright.store.movements import MOVEMENTS, movements

#: The column a window is applied to, for the entities that carry a moment of their own.
_QUERIES.update(MONEY_QUERIES)

WINDOW_COLUMNS: dict[str, str] = {
    # Ageing is a position, not a movement, so its window is on when the money falls due:
    # "what was owed and due by the first of April" is a question an accountant asks.
    "aging": "due_at",
    "aging-sites": "due_at",
    "book": "at",
    "job-margin": "day",
    "cash": "at",
    "cash-weeks": "at",
    "revenue": "at",
    "revenue-quarters": "at",
    "close-years": "at",
    "collection-months": "first_paid_at",
    "chases": "chased_at",
    "book-months": "at",
    "write-off-months": "at",
    "refund-months": "at",
    "credit-months": "at",
    "recovery-months": "at",
    "invoice-months": "at",
    "tax-sites": "at",
    "quote-months": "at",
    "warranty": "at",
    "warranty-models": "at",
    "labour-days": "performed_on",
    "labour-months": "performed_on",
    "technician-months": "performed_on",
    "payments": "paid_at",
    "refunds": "refunded_at",
    "credit-notes": "credited_at",
    "write-offs": "written_off_at",
    "recoveries": "recovered_at",
    "invoices": "issued_at",
    # The two evidence trails carry their own day, so a window on them is a window on when the
    # reading was taken or the shelf was counted - not on when the row happened to be written.
    "condition-readings": "taken_at",
    "stock-counts": "counted_at",
}


def export_rows(
    database: Database,
    name: str,
    *,
    clock: Clock | None = None,
    since: str | None = None,
    until: str | None = None,
) -> list[dict[str, str]]:
    """Rows for one entity, keyed by the declared column names."""
    query = _QUERIES.get(name)
    if query is None:
        raise KeyError(name)
    if query.startswith(MOVEMENTS):
        database.connection.create_function(
            "render_money", 2, lambda amount, code: Money(int(amount), code).render()
        )
        desk = clock or SystemClock()
        cutoff = report_cutoff_before(until, desk.zone)
        today = desk.today() if cutoff is None else day_of(cutoff, desk.zone)
        source = movements(
            database, query, zone=desk.zone, since=since, until=until, today=str(today)
        )
    else:
        params: tuple[object, ...] = ()
        if since is not None or until is not None:
            query, params = _windowed(name, query, since=since, until=until)
        source = database.query(query, params)
    columns = EXPORT_COLUMNS[name]
    # Columns the query does not produce are filled in below, from the row beside them.
    derived = {"credit": {"over_limit"}}
    from_query = tuple(column for column in columns if column not in derived.get(name, set()))
    rows = [
        {column: "" if row[column] is None else str(row[column]) for column in from_query}
        for row in source
    ]
    if name == "credit":
        # The flag is the sign of the headroom already printed beside it, so the file cannot
        # say "over" and "2.00 left" on the same line.
        for row in rows:
            row["over_limit"] = "yes" if float(row["headroom"] or 0) < 0 else "no"
    return rows


def _windowed(
    name: str, query: str, *, since: str | None, until: str | None
) -> tuple[str, tuple[object, ...]]:
    """The same query, cut to a window on the entity's own date column.

    Wrapping rather than rewriting keeps every export statement written once: the window is
    one extra select around whatever the entity already asked for.
    """
    column = WINDOW_COLUMNS.get(name)
    if column is None:
        raise KeyError(name)
    clauses: list[str] = []
    params: list[object] = []
    if since is not None:
        clauses.append(f"{column} >= ?")
        params.append(since)
    if until is not None:
        clauses.append(f"{column} < ?")
        params.append(until)
    # The only interpolated parts are the query already declared in this module and a column
    # name taken from WINDOW_COLUMNS; the dates themselves are bound, never written in.
    windowed = f"SELECT * FROM ({query}) WHERE " + " AND ".join(clauses)  # noqa: S608
    return windowed, tuple(params)


def export_names() -> list[str]:
    return list(EXPORT_COLUMNS)


def export_columns(name: str) -> tuple[str, ...]:
    return EXPORT_COLUMNS[name]


__all__ = [
    "EXPORT_COLUMNS",
    "WINDOW_COLUMNS",
    "export_columns",
    "export_names",
    "export_rows",
]
