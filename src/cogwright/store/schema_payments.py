"""Payments as their own rows, as an append-only migration.

Until now a payment existed only inside the invoice's running total and as an audit
entry: enough to answer "what does this invoice still owe", not enough to answer
"what did this account pay us, and when". A statement needs the second question, so
each payment becomes a row of its own.
"""

from __future__ import annotations

INVOICE_PAYMENTS_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE invoice_payments (
        id                  TEXT PRIMARY KEY,
        invoice_id          TEXT NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
        currency            TEXT NOT NULL CHECK (length(currency) = 3),
        amount_minor        INTEGER NOT NULL CHECK (amount_minor > 0),
        actor               TEXT NOT NULL CHECK (length(trim(actor)) > 0),
        paid_at             TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_payments_invoice ON invoice_payments (invoice_id, paid_at)",
)
