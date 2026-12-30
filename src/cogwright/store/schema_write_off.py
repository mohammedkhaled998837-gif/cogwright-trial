"""Writing off money the shop has given up collecting.

A bad debt used to sit in the receivables for ever: the customer never paid, nobody was going
to chase it, and every report went on counting it as owed. Writing it off is the record that
says so, with the reason, because the reason is what the decision later turns on. The amount
comes off what is owed in the balance view, beside payments and credit notes, so no reader of
"owed" has to remember a second rule.
"""

from __future__ import annotations

from cogwright.store.schema_balances import BALANCES_SCHEMA

WRITE_OFF_SCHEMA: tuple[str, ...] = (
    """
    ALTER TABLE invoices ADD COLUMN written_off_minor INTEGER NOT NULL DEFAULT 0
        CHECK (written_off_minor >= 0)
    """,
    "DROP VIEW invoice_balances",
    *BALANCES_SCHEMA,
)
