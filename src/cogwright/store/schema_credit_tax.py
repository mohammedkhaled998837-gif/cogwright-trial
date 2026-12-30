"""The tax inside a credit note, as an append-only migration.

A credit note reverses part of an invoice, and part of an invoice is tax. Storing only
the gross amount left the tax report unable to say what was actually collected: the
credit came off the money owed but never off the tax, so the two disagreed at the end of
every quarter. The share is written when the note is created and backfilled here for the
notes already in the file.
"""

from __future__ import annotations

CREDIT_TAX_SCHEMA: tuple[str, ...] = (
    """
    ALTER TABLE credit_notes ADD COLUMN tax_minor INTEGER NOT NULL DEFAULT 0
        CHECK (tax_minor >= 0)
    """,
    """
    UPDATE credit_notes
       SET tax_minor = CAST(
               round(
                   amount_minor * 1.0 *
                   (SELECT i.tax_minor FROM invoices i WHERE i.id = credit_notes.invoice_id)
                   / NULLIF((SELECT i.total_minor FROM invoices i
                              WHERE i.id = credit_notes.invoice_id), 0)
               ) AS INTEGER
           )
    """,
)
