"""The money totals against the movements that produced them.

An invoice carries `paid`, `credited` and `written_off` as running totals, and each of them is
the sum of rows recorded elsewhere. The totals exist because every balance reads them and a sum
over rows on every read would be slow, but a total that has drifted from its rows is a wrong
answer that looks right. This module adds the two up and says where they disagree.
"""

from __future__ import annotations

import sqlite3

from cogwright.store.database import Database

#: One query per total: the invoice's figure, and the sum of the rows behind it.
_TOTALS: tuple[tuple[str, str], ...] = (
    (
        "paid",
        """
        SELECT i.number,
               i.paid_minor AS recorded,
               coalesce((SELECT sum(p.amount_minor) FROM invoice_payments p
                          WHERE p.invoice_id = i.id), 0)
               - coalesce((SELECT sum(f.amount_minor) FROM invoice_refunds f
                            WHERE f.invoice_id = i.id), 0) AS from_rows
          FROM invoices i
        """,
    ),
    (
        "credited",
        """
        SELECT i.number,
               i.credited_minor AS recorded,
               coalesce((SELECT sum(n.amount_minor) FROM credit_notes n
                          WHERE n.invoice_id = i.id), 0) AS from_rows
          FROM invoices i
        """,
    ),
    (
        "written off",
        """
        SELECT i.number,
               i.written_off_minor AS recorded,
               coalesce((SELECT sum(w.amount_minor) FROM invoice_write_offs w
                          WHERE w.invoice_id = i.id), 0)
               - coalesce((SELECT sum(r.amount_minor) FROM invoice_recoveries r
                            WHERE r.invoice_id = i.id), 0) AS from_rows
          FROM invoices i
        """,
    ),
)


def money_problems(database: Database) -> list[str]:
    """Every invoice whose running total disagrees with the rows behind it."""
    found: list[str] = []
    for label, query in _TOTALS:
        for row in database.query(query):
            recorded = int(row["recorded"])
            from_rows = int(row["from_rows"])
            if recorded != from_rows:
                found.append(f"{row['number']}: {label} is {recorded} but its rows say {from_rows}")
    return found


def money_summary(database: Database) -> sqlite3.Row | None:
    """The book's totals in one row, for a doctor line that says more than "ok"."""
    return database.query_one(
        """
        SELECT count(*) AS invoices,
               coalesce(sum(total_minor), 0) AS total_minor,
               coalesce(sum(paid_minor), 0) AS paid_minor,
               coalesce(sum(credited_minor), 0) AS credited_minor,
               coalesce(sum(written_off_minor), 0) AS written_off_minor
          FROM invoices
        """
    )


__all__ = ["money_problems", "money_summary"]
