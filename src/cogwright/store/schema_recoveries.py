"""Recoveries, as an append-only migration.

Money can arrive after the shop gave up on it. Until now that was visible only as a payment:
the write-off total went down, and nothing recorded that the customer had come back. A shop
that wants to know whether chasing a debt is worth it needs the other figure - what came back
after the decision - so a recovery gets a row of its own, beside the payment that carried it.
"""

from __future__ import annotations

INVOICE_RECOVERIES_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE invoice_recoveries (
        id                  TEXT PRIMARY KEY,
        invoice_id          TEXT NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
        payment_id          TEXT NOT NULL,
        currency            TEXT NOT NULL CHECK (length(currency) = 3),
        amount_minor        INTEGER NOT NULL CHECK (amount_minor > 0),
        actor               TEXT NOT NULL CHECK (length(trim(actor)) > 0),
        recovered_at        TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_recoveries_invoice ON invoice_recoveries (invoice_id, recovered_at)",
)
