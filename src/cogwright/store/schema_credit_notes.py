"""Credit notes, as an append-only migration.

The void rule already says an invoice that has been paid against must be credited
rather than voided, and until now there was no way to credit one: the invoice state
existed and nothing produced it. A credit note is a document in its own right because
the customer is told about it, and the reason it exists is what the argument later
turns on.
"""

from __future__ import annotations

CREDIT_NOTES_SCHEMA: tuple[str, ...] = (
    """
    ALTER TABLE invoices ADD COLUMN credited_minor INTEGER NOT NULL DEFAULT 0
        CHECK (credited_minor >= 0)
    """,
    """
    CREATE TABLE credit_notes (
        id                  TEXT PRIMARY KEY,
        invoice_id          TEXT NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
        currency            TEXT NOT NULL CHECK (length(currency) = 3),
        amount_minor        INTEGER NOT NULL CHECK (amount_minor > 0),
        reason              TEXT NOT NULL CHECK (length(trim(reason)) > 0),
        actor               TEXT NOT NULL CHECK (length(trim(actor)) > 0),
        credited_at         TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_credit_notes_invoice ON credit_notes (invoice_id, credited_at)",
)
