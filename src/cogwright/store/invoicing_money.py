"""The money rows behind an invoice: payments, credit notes, refunds and write-offs.

Each of these is an append-only row that explains part of an invoice's running total. They are
kept apart from the invoice row itself because a total is a summary and these are the evidence:
when the two disagree, the rows are the truth.
"""

from __future__ import annotations

import sqlite3

from cogwright.specs.errors import StorageError
from cogwright.specs.money import Money
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error


class MoneyRows:
    """Writing and reading the movement rows an invoice total is built from."""

    #: Filled in by the repository that mixes this in.
    _database: Database

    def add_payment(
        self,
        *,
        payment_id: str,
        invoice_id: str,
        amount: Money,
        actor: str,
        paid_at: str,
        original_invoice_id: str | None = None,
    ) -> None:
        """Record one payment against an invoice, as its own row."""
        try:
            self._database.execute(
                "INSERT INTO invoice_payments (id, invoice_id, currency, amount_minor, actor, "
                "paid_at, original_invoice_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    payment_id,
                    invoice_id,
                    amount.currency,
                    amount.minor,
                    actor,
                    paid_at,
                    original_invoice_id,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="payment", detail=f"invoice {invoice_id}"
            ) from failure

    def payments_for_customer(self, customer_id: str) -> list[sqlite3.Row]:
        """Every payment one account made, oldest first, with the invoice it settled."""
        return self._database.query(
            """
            SELECT p.id, p.currency, p.amount_minor, p.actor, p.paid_at,
                   i.number AS invoice_number
              FROM invoice_payments p
              JOIN invoices i ON i.id = p.invoice_id
              JOIN work_orders w ON w.id = i.work_order_id
             WHERE w.customer_id = ?
             ORDER BY p.paid_at, p.id
            """,
            (customer_id,),
        )

    def add_credit_note(
        self,
        *,
        note_id: str,
        invoice_id: str,
        amount: Money,
        tax: Money,
        reason: str,
        actor: str,
        credited_at: str,
    ) -> None:
        """Record one credit note against an invoice, with the tax it gives back."""
        try:
            self._database.execute(
                "INSERT INTO credit_notes (id, invoice_id, currency, amount_minor, tax_minor, "
                "reason, actor, credited_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    note_id,
                    invoice_id,
                    amount.currency,
                    amount.minor,
                    tax.minor,
                    reason,
                    actor,
                    credited_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="credit note", detail=f"invoice {invoice_id}"
            ) from failure

    def add_refund(
        self,
        *,
        refund_id: str,
        invoice_id: str,
        amount: Money,
        reason: str,
        actor: str,
        refunded_at: str,
    ) -> None:
        """Record money paid back to the customer against an invoice."""
        try:
            self._database.execute(
                "INSERT INTO invoice_refunds (id, invoice_id, currency, amount_minor, reason, "
                "actor, refunded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (refund_id, invoice_id, amount.currency, amount.minor, reason, actor, refunded_at),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="refund", detail=f"invoice {invoice_id}"
            ) from failure

    def add_write_off(
        self,
        *,
        write_off_id: str,
        invoice_id: str,
        amount: Money,
        reason: str,
        actor: str,
        written_off_at: str,
    ) -> None:
        """Record one decision to stop expecting money, with the reason behind it."""
        try:
            self._database.execute(
                "INSERT INTO invoice_write_offs (id, invoice_id, currency, amount_minor, reason, "
                "actor, written_off_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    write_off_id,
                    invoice_id,
                    amount.currency,
                    amount.minor,
                    reason,
                    actor,
                    written_off_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="write-off", detail=f"invoice {invoice_id}"
            ) from failure

    def add_recovery(
        self,
        *,
        recovery_id: str,
        invoice_id: str,
        payment_id: str,
        amount: Money,
        actor: str,
        recovered_at: str,
    ) -> None:
        """Record money that arrived after the shop had given up on it."""
        try:
            self._database.execute(
                "INSERT INTO invoice_recoveries (id, invoice_id, payment_id, currency, "
                "amount_minor, actor, recovered_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    recovery_id,
                    invoice_id,
                    payment_id,
                    amount.currency,
                    amount.minor,
                    actor,
                    recovered_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="recovery", detail=f"invoice {invoice_id}"
            ) from failure

    def recoveries_for_customer(self, customer_id: str) -> list[sqlite3.Row]:
        """Every recovery one account paid after a write-off, oldest first."""
        return self._database.query(
            """
            SELECT r.id, r.payment_id, r.currency, r.amount_minor, r.actor, r.recovered_at,
                   i.number AS invoice_number
              FROM invoice_recoveries r
              JOIN invoices i ON i.id = r.invoice_id
              JOIN work_orders o ON o.id = i.work_order_id
             WHERE o.customer_id = ?
             ORDER BY r.recovered_at, r.id
            """,
            (customer_id,),
        )

    def write_offs_for_customer(self, customer_id: str) -> list[sqlite3.Row]:
        """Every write-off one account received, oldest first."""
        return self._database.query(
            """
            SELECT w.id, w.currency, w.amount_minor, w.reason, w.actor, w.written_off_at,
                   i.number AS invoice_number
              FROM invoice_write_offs w
              JOIN invoices i ON i.id = w.invoice_id
              JOIN work_orders o ON o.id = i.work_order_id
             WHERE o.customer_id = ?
             ORDER BY w.written_off_at, w.id
            """,
            (customer_id,),
        )

    def refunds_for_customer(self, customer_id: str) -> list[sqlite3.Row]:
        """Every refund one account received, oldest first."""
        return self._database.query(
            """
            SELECT r.id, r.currency, r.amount_minor, r.reason, r.actor, r.refunded_at,
                   i.number AS invoice_number
              FROM invoice_refunds r
              JOIN invoices i ON i.id = r.invoice_id
              JOIN work_orders w ON w.id = i.work_order_id
             WHERE w.customer_id = ?
             ORDER BY r.refunded_at, r.id
            """,
            (customer_id,),
        )

    def credit_notes_for_customer(self, customer_id: str) -> list[sqlite3.Row]:
        """Every credit note one account received, oldest first."""
        return self._database.query(
            """
            SELECT n.id, n.currency, n.amount_minor, n.tax_minor, n.reason, n.actor,
                   n.credited_at,
                   i.number AS invoice_number
              FROM credit_notes n
              JOIN invoices i ON i.id = n.invoice_id
              JOIN work_orders w ON w.id = i.work_order_id
             WHERE w.customer_id = ?
             ORDER BY n.credited_at, n.id
            """,
            (customer_id,),
        )


__all__ = ["MoneyRows"]
