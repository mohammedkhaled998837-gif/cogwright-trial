"""Chase persistence, and the receivables query the board is built from.

The board needs one row per open invoice with its customer code, so the join lives
here rather than in the domain: the domain decides what is late, the store knows
which tables hold the answer.
"""

from __future__ import annotations

import sqlite3

from cogwright.specs.errors import NotFoundError, StorageError
from cogwright.specs.money import Money
from cogwright.specs.records.collections import Chase
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error


def chase_from_row(row: sqlite3.Row) -> Chase:
    return Chase(
        id=str(row["id"]),
        invoice_id=str(row["invoice_id"]),
        invoice_number=str(row["invoice_number"]),
        step=int(row["step"]),
        step_code=str(row["step_code"]),
        days_overdue=int(row["days_overdue"]),
        outstanding=Money(int(row["outstanding_minor"]), str(row["currency"])),
        actor=str(row["actor"]),
        note=str(row["note"]),
        chased_at=str(row["chased_at"]),
    )


class ChaseRepository:
    """Reads and writes the `invoice_chases` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, chase: Chase) -> Chase:
        try:
            self._database.execute(
                "INSERT INTO invoice_chases (id, invoice_id, invoice_number, step, step_code, "
                "days_overdue, currency, outstanding_minor, actor, note, chased_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    chase.id,
                    chase.invoice_id,
                    chase.invoice_number,
                    chase.step,
                    chase.step_code,
                    chase.days_overdue,
                    chase.outstanding.currency,
                    chase.outstanding.minor,
                    chase.actor,
                    chase.note,
                    chase.chased_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="chase", detail=f"invoice {chase.invoice_number}"
            ) from failure
        return chase

    def get(self, chase_id: str) -> Chase:
        row = self._database.query_one(
            "SELECT id, invoice_id, invoice_number, step, step_code, days_overdue, currency, "
            "outstanding_minor, actor, note, chased_at FROM invoice_chases WHERE id = ?",
            (chase_id,),
        )
        if row is None:
            raise NotFoundError("no such chase", chase_id=chase_id)
        return chase_from_row(row)

    def for_invoice(self, invoice_id: str) -> list[Chase]:
        rows = self._database.query(
            "SELECT id, invoice_id, invoice_number, step, step_code, days_overdue, currency, "
            "outstanding_minor, actor, note, chased_at FROM invoice_chases "
            "WHERE invoice_id = ? ORDER BY chased_at, step",
            (invoice_id,),
        )
        return [chase_from_row(row) for row in rows]

    def steps_sent(self, invoice_id: str) -> set[int]:
        rows = self._database.query(
            "SELECT step FROM invoice_chases WHERE invoice_id = ?", (invoice_id,)
        )
        return {int(row["step"]) for row in rows}

    def for_customer(self, customer_id: str) -> list[Chase]:
        """Every collections notice sent to one account, oldest first."""
        rows = self._database.query(
            """
            SELECT ch.id, ch.invoice_id, ch.invoice_number, ch.step, ch.step_code,
                   ch.days_overdue, ch.currency, ch.outstanding_minor, ch.actor, ch.note,
                   ch.chased_at
              FROM invoice_chases ch
              JOIN invoices i ON i.id = ch.invoice_id
              JOIN work_orders w ON w.id = i.work_order_id
             WHERE w.customer_id = ?
             ORDER BY ch.chased_at, ch.step
            """,
            (customer_id,),
        )
        return [chase_from_row(row) for row in rows]

    def open_receivables(self) -> list[sqlite3.Row]:
        """Every invoice with money still owed, oldest due date first."""
        return self._database.query(
            """
            SELECT b.invoice_id, b.number, b.due_at, b.total_minor, b.paid_minor,
                   b.outstanding_minor AS due_minor, b.currency,
                   c.code AS customer_code,
                   (SELECT max(ch.chased_at) FROM invoice_chases ch
                     WHERE ch.invoice_id = b.invoice_id) AS last_chased_at
              FROM invoice_balances b
              JOIN customers c ON c.id = b.customer_id
             WHERE b.state IN ('issued', 'part_paid')
               AND b.outstanding_minor > 0
             ORDER BY b.due_at
            """
        )
