"""One place that says what an invoice still owes, as a view.

The `_V1` text is the frozen history: migration 16 ran it, and it is never edited again.
The live definition is `BALANCES_SCHEMA` at the foot of this file.

The same subtraction was written in five queries and every one of them forgot the credit
notes: a bill credited in full still counted as owed by the credit limit, still sat on
the collections board, and still showed in the receivables report. A view is the only
place in SQLite where the rule can live once and be read by everyone.
"""

from __future__ import annotations

BALANCES_SCHEMA_V1: tuple[str, ...] = (
    """
    CREATE VIEW invoice_balances AS
    SELECT i.id                AS invoice_id,
           i.number            AS number,
           i.state             AS state,
           i.currency          AS currency,
           i.total_minor       AS total_minor,
           i.paid_minor        AS paid_minor,
           i.credited_minor    AS credited_minor,
           i.due_at            AS due_at,
           i.issued_at         AS issued_at,
           i.work_order_id     AS work_order_id,
           w.customer_id       AS customer_id,
           (i.total_minor - i.paid_minor - i.credited_minor) AS outstanding_minor
      FROM invoices i
      JOIN work_orders w ON w.id = i.work_order_id
    """,
)


#: The live definition. A written-off amount is money the shop has decided not to collect, so
#: it comes off what is owed exactly as a payment and a credit note do - and every report that
#: asks what a customer owes reads this column, so no reader has to remember the rule.
BALANCES_SCHEMA: tuple[str, ...] = (
    """
    CREATE VIEW invoice_balances AS
    SELECT i.id                AS invoice_id,
           i.number            AS number,
           i.state             AS state,
           i.currency          AS currency,
           i.total_minor       AS total_minor,
           i.paid_minor        AS paid_minor,
           i.credited_minor    AS credited_minor,
           i.written_off_minor AS written_off_minor,
           i.due_at            AS due_at,
           i.issued_at         AS issued_at,
           i.work_order_id     AS work_order_id,
           w.customer_id       AS customer_id,
           (i.total_minor - i.paid_minor - i.credited_minor - i.written_off_minor)
                               AS outstanding_minor
      FROM invoices i
      JOIN work_orders w ON w.id = i.work_order_id
    """,
)
