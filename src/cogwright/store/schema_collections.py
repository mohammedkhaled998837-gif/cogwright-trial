"""The chase log: every collections notice that went out, as its own migration.

One table, because a chase is a fact about an invoice and nothing else points at it.
The unique key on (invoice_id, step) is the database's own promise that a rung of the
ladder is climbed once: a retried command cannot send the same notice twice.
"""

from __future__ import annotations

COLLECTIONS_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE invoice_chases (
        id                  TEXT PRIMARY KEY,
        invoice_id          TEXT NOT NULL REFERENCES invoices (id) ON DELETE CASCADE,
        invoice_number      TEXT NOT NULL CHECK (length(trim(invoice_number)) > 0),
        step                INTEGER NOT NULL CHECK (step BETWEEN 1 AND 4),
        step_code           TEXT NOT NULL CHECK (length(trim(step_code)) > 0),
        days_overdue        INTEGER NOT NULL CHECK (days_overdue >= 0),
        currency            TEXT NOT NULL CHECK (length(currency) = 3),
        outstanding_minor   INTEGER NOT NULL CHECK (outstanding_minor >= 0),
        actor               TEXT NOT NULL CHECK (length(trim(actor)) > 0),
        note                TEXT NOT NULL DEFAULT '',
        chased_at           TEXT NOT NULL,
        UNIQUE (invoice_id, step)
    )
    """,
    "CREATE INDEX idx_chases_invoice ON invoice_chases (invoice_id, chased_at)",
    "CREATE INDEX idx_chases_recent ON invoice_chases (chased_at)",
)
