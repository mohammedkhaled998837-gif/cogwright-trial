"""Write-offs as rows, as an append-only migration.

The first write-off release kept only a total on the invoice, which answers "how much is still
owed" and nothing else. A statement has to answer a different question - when the shop gave up,
how much, and why - and a total cannot. So a write-off gets a row of its own, exactly as a
payment and a refund do, and the invoice keeps the total it needs for the balance view.
"""

from __future__ import annotations

INVOICE_WRITE_OFFS_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE invoice_write_offs (
        id                  TEXT PRIMARY KEY,
        invoice_id          TEXT NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
        currency            TEXT NOT NULL CHECK (length(currency) = 3),
        amount_minor        INTEGER NOT NULL CHECK (amount_minor > 0),
        reason              TEXT NOT NULL CHECK (length(trim(reason)) > 0),
        actor               TEXT NOT NULL CHECK (length(trim(actor)) > 0),
        written_off_at      TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_write_offs_invoice ON invoice_write_offs (invoice_id, written_off_at)",
)
