"""Invoice persistence: the billed record and what has been paid against it.

Kept beside the quotation and line repositories rather than in one file with them: an
invoice is the record a customer argues with, and its own module is where its constraints
are written down.
"""

from __future__ import annotations

import sqlite3

from cogwright.specs.enums import InvoiceState
from cogwright.specs.errors import NotFoundError, StorageError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import INVOICE_PREFIX, Invoice
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error
from cogwright.store.invoicing_money import MoneyRows

_INVOICE_COLUMNS = (
    "id, number, work_order_id, quotation_id, state, currency, subtotal_minor, tax_minor, "
    "total_minor, paid_minor, credited_minor, written_off_minor, issued_at, due_at, "
    "note, created_at, updated_at"
)


def invoice_from_row(row: sqlite3.Row) -> Invoice:
    currency = str(row["currency"])
    issued = row["issued_at"]
    due = row["due_at"]
    return Invoice(
        id=str(row["id"]),
        number=str(row["number"]),
        work_order_id=str(row["work_order_id"]),
        quotation_id=str(row["quotation_id"]),
        state=InvoiceState(str(row["state"])),
        subtotal=Money(int(row["subtotal_minor"]), currency),
        tax=Money(int(row["tax_minor"]), currency),
        total=Money(int(row["total_minor"]), currency),
        paid=Money(int(row["paid_minor"]), currency),
        credited=Money(int(row["credited_minor"]), currency),
        written_off=Money(int(row["written_off_minor"]), currency),
        issued_at=None if issued is None else str(issued),
        due_at=None if due is None else str(due),
        note=str(row["note"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class InvoiceRepository(MoneyRows):
    """Reads and writes the `invoices` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, invoice: Invoice) -> Invoice:
        try:
            self._database.execute(
                "INSERT INTO invoices (id, number, work_order_id, quotation_id, state, currency, "
                "subtotal_minor, tax_minor, total_minor, paid_minor, credited_minor, "
                "written_off_minor, issued_at, "
                "due_at, note, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    invoice.id,
                    invoice.number,
                    invoice.work_order_id,
                    invoice.quotation_id,
                    invoice.state.value,
                    invoice.currency,
                    invoice.subtotal.minor,
                    invoice.tax.minor,
                    invoice.total.minor,
                    invoice.paid.minor,
                    invoice.credited.minor if invoice.credited is not None else 0,
                    invoice.written_off.minor if invoice.written_off is not None else 0,
                    invoice.issued_at,
                    invoice.due_at,
                    invoice.note,
                    invoice.created_at,
                    invoice.updated_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="invoice", detail=f"number {invoice.number}"
            ) from failure
        return invoice

    def get(self, invoice_id: str) -> Invoice:
        parse_id(invoice_id, INVOICE_PREFIX)
        row = self._database.query_one(
            "SELECT id, number, work_order_id, quotation_id, state, currency, subtotal_minor, "
            "tax_minor, total_minor, paid_minor, credited_minor, written_off_minor, "
            "issued_at, due_at, note, "
            "created_at, updated_at FROM invoices WHERE id = ?",
            (invoice_id,),
        )
        if row is None:
            raise NotFoundError("no such invoice", invoice_id=invoice_id)
        return invoice_from_row(row)

    def by_number(self, number: str) -> Invoice:
        row = self._database.query_one(
            "SELECT id, number, work_order_id, quotation_id, state, currency, subtotal_minor, "
            "tax_minor, total_minor, paid_minor, credited_minor, written_off_minor, "
            "issued_at, due_at, note, "
            "created_at, updated_at FROM invoices WHERE number = ?",
            (number.strip(),),
        )
        if row is None:
            raise NotFoundError("no such invoice", number=number)
        return invoice_from_row(row)

    def for_work_order(self, work_order_id: str) -> Invoice | None:
        row = self._database.query_one(
            "SELECT id, number, work_order_id, quotation_id, state, currency, subtotal_minor, "
            "tax_minor, total_minor, paid_minor, credited_minor, written_off_minor, "
            "issued_at, due_at, note, "
            "created_at, updated_at FROM invoices WHERE work_order_id = ? "
            "ORDER BY (state = 'void'), created_at DESC, rowid DESC LIMIT 1",
            (work_order_id,),
        )
        return None if row is None else invoice_from_row(row)

    def open_balance(self, customer_id: str) -> int:
        """What one account owes across its open invoices, in minor units."""
        row = self._database.query_one(
            """
            SELECT coalesce(sum(b.outstanding_minor), 0) AS open_minor
              FROM invoice_balances b
             WHERE b.customer_id = ?
               AND b.state IN ('issued', 'part_paid')
            """,
            (customer_id,),
        )
        return 0 if row is None else int(row["open_minor"])

    def all_for_customer(self, customer_id: str) -> list[Invoice]:
        """Every invoice the account was sent, void ones aside, oldest first."""
        rows = self._database.query(
            """
            SELECT i.id, i.number, i.work_order_id, i.quotation_id, i.state, i.currency,
                   i.subtotal_minor, i.tax_minor, i.total_minor, i.paid_minor,
                   i.credited_minor, i.written_off_minor, i.issued_at, i.due_at, i.note,
                   i.created_at, i.updated_at
              FROM invoices i
              JOIN work_orders w ON w.id = i.work_order_id
             WHERE w.customer_id = ?
               AND i.state <> 'void'
             ORDER BY coalesce(i.issued_at, i.created_at), i.number
            """,
            (customer_id,),
        )
        return [invoice_from_row(row) for row in rows]

    def open_for_customer(self, customer_id: str) -> list[Invoice]:
        """The invoices one account still owes on, oldest due date first.

        The order is the whole point: a receipt goes to the oldest debt, because the
        customer who pays a lump sum means the oldest bill and the shop that spreads it
        any other way is arguing about interest it never charged.
        """
        rows = self._database.query(
            """
            SELECT i.id, i.number, i.work_order_id, i.quotation_id, i.state, i.currency,
                   i.subtotal_minor, i.tax_minor, i.total_minor, i.paid_minor,
                   i.credited_minor, i.written_off_minor, i.issued_at, i.due_at, i.note,
                   i.created_at, i.updated_at
              FROM invoices i
              JOIN invoice_balances b ON b.invoice_id = i.id
             WHERE b.customer_id = ?
               AND b.state IN ('issued', 'part_paid')
               AND b.outstanding_minor > 0
             ORDER BY coalesce(i.due_at, i.issued_at), i.number
            """,
            (customer_id,),
        )
        return [invoice_from_row(row) for row in rows]

    def list(
        self,
        *,
        state: InvoiceState | None = None,
        limit: int = 100,
        since: str | None = None,
        until: str | None = None,
        customer_code: str | None = None,
    ) -> list[Invoice]:
        """Invoices newest first, optionally in one state, one account and inside one window.

        The window is on the issue date, falling back to when the row was written for an
        invoice that was never issued: a draft still belongs to the day it was made.
        """
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        columns = (
            "SELECT id, number, work_order_id, quotation_id, state, currency, subtotal_minor, "
            "tax_minor, total_minor, paid_minor, credited_minor, written_off_minor, "
            "issued_at, due_at, note, "
            "created_at, updated_at FROM invoices"
        )
        clauses: list[str] = []
        values: list[object] = []
        if state is not None:
            clauses.append("state = ?")
            values.append(state.value)
        if since is not None:
            clauses.append("coalesce(issued_at, created_at) >= ?")
            values.append(since)
        if until is not None:
            clauses.append("coalesce(issued_at, created_at) < ?")
            values.append(until)
        if customer_code is not None:
            clauses.append(
                "work_order_id IN (SELECT o.id FROM work_orders o JOIN customers c "
                "ON c.id = o.customer_id WHERE c.code = ?)"
            )
            values.append(customer_code)
        where = "" if not clauses else " WHERE " + " AND ".join(clauses)
        rows = self._database.query(
            f"{columns}{where} ORDER BY created_at DESC LIMIT ?", (*values, limit)
        )
        return [invoice_from_row(row) for row in rows]

    def set_due_date(self, *, invoice_id: str, due_at: str, updated_at: str) -> Invoice:
        """Move the day a bill falls due, and nothing else.

        Kept apart from `save`, which writes the money and the state: a terms change touches one
        column, and routing it through `save` would rewrite a bill's whole money side to move a
        date.
        """
        try:
            self._database.execute(
                "UPDATE invoices SET due_at = ?, updated_at = ? WHERE id = ?",
                (due_at, updated_at, invoice_id),
            )
        except StorageError as failure:
            raise as_domain_error(failure, entity="invoice", detail=f"id {invoice_id}") from failure
        return self.get(invoice_id)

    def save(self, invoice: Invoice) -> Invoice:
        try:
            self._database.execute(
                "UPDATE invoices SET state = ?, paid_minor = ?, credited_minor = ?, "
                "written_off_minor = ?, note = ?, updated_at = ? WHERE id = ?",
                (
                    invoice.state.value,
                    invoice.paid.minor,
                    invoice.credited.minor if invoice.credited is not None else 0,
                    invoice.written_off.minor if invoice.written_off is not None else 0,
                    invoice.note,
                    invoice.updated_at,
                    invoice.id,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(failure, entity="invoice", detail=f"id {invoice.id}") from failure
        return self.get(invoice.id)
