"""Migration 23. Keep cancellation dates, closed months and payment references."""

from __future__ import annotations

POSTINGS_SCHEMA = (
    "ALTER TABLE invoices ADD COLUMN voided_at TEXT",
    "ALTER TABLE quotations ADD COLUMN superseded_at TEXT",
    "ALTER TABLE quotations ADD COLUMN declined_at TEXT",
    """
    UPDATE quotations SET issued_at=(
        SELECT a.at FROM audit_log a WHERE a.entity='quotation' AND a.entity_id=quotations.id
          AND a.action='quotation.issue' ORDER BY a.id LIMIT 1
    ) WHERE issued_at IS NULL AND state<>'draft'
    """,
    """
    UPDATE quotations SET accepted_at=(
        SELECT a.at FROM audit_log a WHERE a.entity='quotation' AND a.entity_id=quotations.id
          AND a.action='quotation.accept' ORDER BY a.id LIMIT 1
    ) WHERE accepted_at IS NULL AND state='accepted'
    """,
    """
    CREATE TABLE legacy_returns AS
        SELECT id AS audit_id FROM audit_log
         WHERE entity='work_order' AND action IN ('part.unfit','labour.unbook')
    """,
    """
    UPDATE quotations SET superseded_at = (
        SELECT n.issued_at FROM quotations n WHERE n.work_order_id=quotations.work_order_id
          AND n.revision=quotations.revision+1
    ) WHERE state='superseded'
    """,
    """
    UPDATE quotations SET declined_at = (
        SELECT a.at FROM audit_log a WHERE a.entity_id = quotations.id
          AND a.entity = 'quotation' AND a.action = 'quotation.decline' ORDER BY a.id LIMIT 1
    ) WHERE state='declined'
    """,
    "ALTER TABLE invoice_payments ADD COLUMN original_invoice_id TEXT REFERENCES invoices(id)",
    """
    UPDATE invoices SET voided_at = (
        SELECT a.at FROM audit_log a WHERE a.entity_id = invoices.id
          AND a.entity = 'invoice' AND a.action = 'invoice.void' ORDER BY a.id LIMIT 1
    ) WHERE state = 'void'
    """,
    """
    UPDATE invoices SET issued_at = (
        SELECT a.at FROM audit_log a WHERE a.entity_id = invoices.id
          AND a.entity = 'invoice' AND a.action = 'invoice.issue' ORDER BY a.id LIMIT 1
    ) WHERE issued_at IS NULL AND state <> 'draft'
    """,
    """CREATE TABLE history_gaps (
           invoice_id TEXT PRIMARY KEY REFERENCES invoices(id), event TEXT NOT NULL
       )""",
    """CREATE TABLE closed_months (
           month TEXT PRIMARY KEY, closed_at TEXT NOT NULL, actor TEXT NOT NULL
       )""",
    """CREATE TABLE payment_references (
           reference TEXT PRIMARY KEY, paid_at TEXT NOT NULL, actor TEXT NOT NULL
       )""",
    """CREATE TABLE booking_returns (
           id INTEGER PRIMARY KEY, work_order_id TEXT NOT NULL REFERENCES work_orders(id),
           line_id TEXT NOT NULL, returned_at TEXT NOT NULL, booked_on TEXT NOT NULL,
           part_id TEXT, quantity INTEGER, unit_price_minor INTEGER, unit_cost_minor INTEGER,
           recorded_at TEXT, technician TEXT, rate_class TEXT,
           hours_hundredths INTEGER, rate_minor INTEGER
       )""",
)
