"""Refunds, as an append-only migration.

A credit note on an invoice the customer has already paid is not a discount, it is
money the shop owes back. Refunds get their own rows for the same reason payments do:
"what did we pay out, when, and why" is a question a statement has to answer, and the
invoice's paid total alone cannot.
"""

from __future__ import annotations

INVOICE_REFUNDS_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE invoice_refunds (
        id                  TEXT PRIMARY KEY,
        invoice_id          TEXT NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
        currency            TEXT NOT NULL CHECK (length(currency) = 3),
        amount_minor        INTEGER NOT NULL CHECK (amount_minor > 0),
        reason              TEXT NOT NULL CHECK (length(trim(reason)) > 0),
        actor               TEXT NOT NULL CHECK (length(trim(actor)) > 0),
        refunded_at         TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_refunds_invoice ON invoice_refunds (invoice_id, refunded_at)",
)
