"""Customer persistence: SQL in, records out, nothing decided here."""

from __future__ import annotations

import sqlite3

from cogwright.specs.enums import PaymentTerms
from cogwright.specs.errors import NotFoundError, StorageError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money
from cogwright.specs.records import CUSTOMER_PREFIX, Customer
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error

_COLUMNS = "id, code, name, currency, terms, tax_exempt, notes, created_at, updated_at"


def customer_from_row(row: sqlite3.Row) -> Customer:
    return Customer(
        id=str(row["id"]),
        code=str(row["code"]),
        name=str(row["name"]),
        currency=str(row["currency"]),
        terms=PaymentTerms(str(row["terms"])),
        tax_exempt=bool(row["tax_exempt"]),
        notes=str(row["notes"]),
        credit_limit=(
            None
            if row["credit_limit_minor"] is None
            else Money(int(row["credit_limit_minor"]), str(row["currency"]))
        ),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class CustomerRepository:
    """Reads and writes the `customers` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, customer: Customer) -> Customer:
        try:
            self._database.execute(
                "INSERT INTO customers (id, code, name, currency, terms, tax_exempt, notes, "
                "credit_limit_minor, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    customer.id,
                    customer.code,
                    customer.name,
                    customer.currency,
                    customer.terms.value,
                    int(customer.tax_exempt),
                    customer.notes,
                    None if customer.credit_limit is None else customer.credit_limit.minor,
                    customer.created_at,
                    customer.updated_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="customer", detail=f"code {customer.code}"
            ) from failure
        return customer

    def get(self, customer_id: str) -> Customer:
        parse_id(customer_id, CUSTOMER_PREFIX)
        row = self._database.query_one(
            "SELECT id, code, name, currency, terms, tax_exempt, notes, credit_limit_minor, "
            "created_at, updated_at FROM customers WHERE id = ?",
            (customer_id,),
        )
        if row is None:
            raise NotFoundError("no such customer", customer_id=customer_id)
        return customer_from_row(row)

    def find_by_code(self, code: str) -> Customer | None:
        row = self._database.query_one(
            "SELECT id, code, name, currency, terms, tax_exempt, notes, credit_limit_minor, "
            "created_at, updated_at FROM customers WHERE code = ?",
            (code.strip().upper(),),
        )
        return None if row is None else customer_from_row(row)

    def list(self, *, limit: int = 100, offset: int = 0) -> list[Customer]:
        _check_page(limit, offset)
        rows = self._database.query(
            "SELECT id, code, name, currency, terms, tax_exempt, notes, credit_limit_minor, "
            "created_at, updated_at FROM customers ORDER BY code LIMIT ? OFFSET ?",
            (limit, offset),
        )
        return [customer_from_row(row) for row in rows]

    def count(self) -> int:
        return int(self._database.scalar("SELECT count(*) FROM customers") or 0)

    def save(self, customer: Customer) -> Customer:
        """Write the mutable fields of an existing customer."""
        try:
            self._database.execute(
                """
                UPDATE customers
                   SET code = ?, name = ?, terms = ?, tax_exempt = ?, notes = ?,
                       credit_limit_minor = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    customer.code,
                    customer.name,
                    customer.terms.value,
                    int(customer.tax_exempt),
                    customer.notes,
                    None if customer.credit_limit is None else customer.credit_limit.minor,
                    customer.updated_at,
                    customer.id,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="customer", detail=f"code {customer.code}"
            ) from failure
        return self.get(customer.id)

    def delete(self, customer_id: str) -> None:
        """Remove a customer, refusing when anything still refers to it."""
        self.get(customer_id)
        try:
            self._database.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="customer", detail=f"id {customer_id}"
            ) from failure


def _check_page(limit: int, offset: int) -> None:
    if limit < 1 or limit > 1000:
        raise ValidationError("limit must be between 1 and 1000", limit=limit)
    if offset < 0:
        raise ValidationError("offset must not be negative", offset=offset)
