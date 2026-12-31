"""One dated journal for the statements, period totals and balances at a cutoff.

Amounts on the source documents are positive. Billing, cash and changes in receivables
have their own signs. A recovery cancels part of a loss while the linked payment carries
all the cash, including any part which settled ordinary debt.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import date
from typing import Any

from cogwright.specs.clock import start_of_day, to_iso
from cogwright.specs.errors import StorageError, ValidationError
from cogwright.store.database import Database

MOVEMENTS = """
WITH journal(invoice_id, id, kind, at, amount_minor, tax, reason, actor) AS (
    SELECT id, id, 'invoice', issued_at, total_minor, tax_minor, note, ''
      FROM invoices WHERE issued_at IS NOT NULL
    UNION ALL
    SELECT id, id, 'void', voided_at, total_minor, -tax_minor, '', ''
      FROM invoices WHERE voided_at IS NOT NULL
    UNION ALL
    SELECT invoice_id, id, 'credit', credited_at, amount_minor, -tax_minor, reason, actor
      FROM credit_notes
    UNION ALL
    SELECT coalesce(original_invoice_id,invoice_id), id, 'payment', paid_at, amount_minor,
           0, '', actor FROM invoice_payments
    UNION ALL
    SELECT invoice_id, id, 'refund', refunded_at, amount_minor, 0, reason, actor
      FROM invoice_refunds
    UNION ALL
    SELECT invoice_id, id, 'write-off', written_off_at, amount_minor, 0, reason, actor
      FROM invoice_write_offs
    UNION ALL
    SELECT invoice_id, id, 'recovery', recovered_at, amount_minor, 0, '', actor
      FROM invoice_recoveries
), history AS (
    SELECT j.*, i.number, i.currency, i.work_order_id, w.customer_id, w.site_id,
           shop_day(j.at, :zone) AS day,
           CASE WHEN kind IN ('invoice','void') AND i.voided_at IS NOT NULL
                     AND shop_day(i.voided_at, :zone) = shop_day(i.issued_at, :zone)
                     AND (:moment IS NULL OR i.voided_at <= :moment)
                     AND (:until IS NULL OR i.voided_at < :until)
                     AND (:since IS NULL OR i.issued_at >= :since)
                THEN 1 ELSE 0 END AS cancelled_same_day,
           CASE kind WHEN 'invoice' THEN amount_minor WHEN 'credit' THEN -amount_minor
                     WHEN 'void' THEN -amount_minor ELSE 0 END AS billed,
           CASE kind WHEN 'payment' THEN amount_minor WHEN 'refund' THEN -amount_minor
                     ELSE 0 END AS cash,
           CASE kind WHEN 'write-off' THEN amount_minor WHEN 'recovery' THEN -amount_minor
                     ELSE 0 END AS loss,
           coalesce((SELECT json_extract(a.payload, '$.from') FROM audit_log a
                     WHERE a.entity = 'invoice' AND a.entity_id = i.id
                       AND a.action = 'invoice.due_date' AND a.at > j.at
                     ORDER BY a.at, a.id LIMIT 1), i.due_at) AS event_due_at
      FROM journal j JOIN invoices i ON i.id = j.invoice_id
      JOIN work_orders w ON w.id = i.work_order_id
     WHERE (:until IS NULL OR j.at < :until) AND (:moment IS NULL OR j.at <= :moment)
       AND (:account IS NULL OR w.customer_id = :account)
), movements AS (
    SELECT *, billed - cash - loss AS delta, substr(day, 1, 7) AS period
      FROM history WHERE (:since IS NULL OR at >= :since)
), applications AS (
    -- A late receipt belongs to the bill that existed on the date of payment.
    -- Its balance follows that same quote through any subsequent reissues.
    SELECT h.*, coalesce((
        SELECT b.id FROM invoices b JOIN invoices last ON b.quotation_id = last.quotation_id
         WHERE last.id = p.invoice_id AND b.rowid <= last.rowid
           AND (:until IS NULL OR b.issued_at < :until)
           AND (:moment IS NULL OR b.issued_at <= :moment)
         ORDER BY b.rowid DESC LIMIT 1
    ), h.invoice_id) AS applied_to
      FROM history h LEFT JOIN invoice_payments p
        ON h.kind='payment' AND p.id=h.id AND p.original_invoice_id IS NOT NULL
), balances AS (
    SELECT i.id AS invoice_id, i.number, h.customer_id, h.site_id, h.currency, i.total_minor,
           sum(h.billed - h.cash - h.loss) AS outstanding_minor, sum(h.cash) AS paid_minor,
           sum(h.loss) AS written_off_minor,
           sum(CASE WHEN h.kind = 'credit' THEN h.amount_minor ELSE 0 END) AS credited_minor,
           max(h.kind = 'void') AS voided,
           coalesce((SELECT json_extract(a.payload, '$.from') FROM audit_log a
                     WHERE a.entity = 'invoice' AND a.entity_id = i.id
                       AND a.action = 'invoice.due_date'
                       AND (a.at >= :until OR a.at > :moment)
                     ORDER BY a.at, a.id LIMIT 1), i.due_at) AS due_at
      FROM applications h JOIN invoices i ON i.id = h.applied_to
     GROUP BY i.id
), first_payments AS (
    SELECT h.invoice_id, h.customer_id, i.issued_at, min(h.at) AS first_paid_at
      FROM history h JOIN invoices i ON i.id = h.invoice_id
     WHERE h.kind = 'payment' GROUP BY h.invoice_id
    HAVING :since IS NULL OR min(h.at) >= :since
), documents AS (
    SELECT i.id, i.number, i.work_order_id, i.quotation_id, i.currency,
           (SELECT json_extract(a.payload,'$.supplement_to') FROM audit_log a
             WHERE a.entity='invoice' AND a.entity_id=i.id AND a.action='invoice.issue'
             ORDER BY a.id LIMIT 1) AS supplement_to,
           i.subtotal_minor, i.tax_minor, i.total_minor, i.issued_at,
           b.due_at, b.paid_minor, b.credited_minor, b.written_off_minor, b.outstanding_minor,
           i.note, i.created_at,
           CASE WHEN :until IS NULL THEN i.updated_at ELSE
               max((SELECT max(at) FROM history h WHERE h.invoice_id = i.id),
                   coalesce((SELECT max(a.at) FROM audit_log a WHERE a.entity_id = i.id
                             AND a.action = 'invoice.due_date' AND a.at < :until),i.issued_at))
           END AS updated_at,
           CASE WHEN :until IS NULL THEN i.state WHEN b.voided THEN 'void'
                WHEN b.credited_minor = i.total_minor AND b.credited_minor > 0 THEN 'credited'
                WHEN b.paid_minor > 0 AND b.paid_minor+b.credited_minor=i.total_minor THEN 'paid'
                WHEN b.paid_minor > 0 THEN 'part_paid' ELSE 'issued' END AS state
      FROM invoices i JOIN balances b ON b.invoice_id = i.id
     WHERE :since IS NULL OR i.issued_at >= :since
), quote_actions(quote_id,at,priced,accepted,declined) AS (
    SELECT id, issued_at, 1,0,0 FROM quotations WHERE issued_at IS NOT NULL
    UNION ALL
    SELECT q.id, coalesce(q.superseded_at,n.issued_at), -1,
           CASE WHEN q.accepted_at IS NULL THEN 0 ELSE -1 END,0 FROM quotations q
      LEFT JOIN quotations n ON n.work_order_id=q.work_order_id AND n.revision=q.revision+1
     WHERE q.state='superseded'
    UNION ALL
    SELECT id, accepted_at, 0,1,0 FROM quotations WHERE accepted_at IS NOT NULL
    UNION ALL
    SELECT id, declined_at, 0,0,1 FROM quotations WHERE declined_at IS NOT NULL
), pricing AS (
    SELECT q.id, q.work_order_id, q.currency, a.at, substr(shop_day(a.at,:zone),1,7) AS month,
           a.priced, a.accepted, a.declined, q.total_minor * a.accepted AS won_minor,
           q.total_minor * a.priced AS total_minor, q.covered_minor * a.priced AS covered_minor,
           q.labour_minor * a.priced AS labour_minor, q.parts_minor * a.priced AS parts_minor
      FROM quote_actions a JOIN quotations q ON q.id = a.quote_id
     WHERE a.at IS NOT NULL AND (:since IS NULL OR a.at >= :since)
       AND (:until IS NULL OR a.at < :until)
), original_labour AS (
    SELECT id, work_order_id, performed_on, recorded_at, technician, rate_class,
           hours_hundredths, rate_minor
      FROM work_order_labour
    UNION ALL
    SELECT line_id, work_order_id, booked_on, recorded_at, technician, rate_class,
           hours_hundredths, rate_minor
      FROM booking_returns WHERE technician IS NOT NULL
), labour_entries AS (
    -- Retain the real service day on the line. Only an explicit correction
    -- reports on its posting day, even after that line is itself returned.
    SELECT l.id,l.work_order_id,
           CASE WHEN a.id IS NULL THEN l.performed_on
                ELSE shop_day(l.recorded_at,:zone) END AS performed_on,
           l.recorded_at,l.technician,l.rate_class,l.hours_hundredths,l.rate_minor
      FROM original_labour l LEFT JOIN audit_log a
        ON a.entity='work_order' AND a.entity_id=l.work_order_id AND a.action='labour.book'
       AND json_extract(a.payload,'$.correction')=1 AND json_extract(a.payload,'$.line_id')=l.id
    UNION ALL
    SELECT line_id, work_order_id, shop_day(returned_at,:zone), returned_at,
           technician, rate_class, -hours_hundredths, rate_minor
      FROM booking_returns WHERE technician IS NOT NULL
), valued AS (
    SELECT l.*,w.currency, CASE WHEN hours_hundredths < 0 THEN -1 ELSE 1 END
           * ((abs(hours_hundredths) * rate_minor + 50) / 100) AS value_minor
      FROM labour_entries l JOIN work_orders w ON w.id=l.work_order_id
), booked AS (
    SELECT *, shop_day(recorded_at,:zone) AS day FROM valued
     WHERE (:since IS NULL OR recorded_at >= :since) AND (:until IS NULL OR recorded_at < :until)
), labour AS (
    SELECT * FROM valued
     WHERE (:since IS NULL OR performed_on >= shop_day(:since,:zone))
       AND (:until IS NULL OR performed_on < shop_day(:until,:zone))
), part_entries AS (
    SELECT id, work_order_id, recorded_at, part_id, quantity, unit_price_minor, unit_cost_minor
      FROM work_order_parts
    UNION ALL
    SELECT line_id, work_order_id, booked_on, part_id, quantity, unit_price_minor, unit_cost_minor
      FROM booking_returns WHERE part_id IS NOT NULL
    UNION ALL
    SELECT line_id, work_order_id, returned_at, part_id, -quantity,
           unit_price_minor, unit_cost_minor
      FROM booking_returns WHERE part_id IS NOT NULL
), fitted AS (
    SELECT *, shop_day(recorded_at,:zone) AS day FROM part_entries
     WHERE (:since IS NULL OR recorded_at >= :since) AND (:until IS NULL OR recorded_at < :until)
)
, job_states AS (
    SELECT w.*,
           CASE WHEN :until IS NULL OR w.updated_at < :until THEN w.state
                WHEN EXISTS (SELECT 1 FROM invoices i WHERE i.work_order_id=w.id
                             AND i.issued_at < :until
                             AND (i.voided_at IS NULL OR i.voided_at >= :until)) THEN 'invoiced'
                ELSE coalesce((SELECT json_extract(a.payload,'$.from') FROM audit_log a
                         WHERE a.entity='work_order' AND a.entity_id=w.id
                           AND a.action='work_order.transition' AND a.at>=:until
                         ORDER BY a.at,a.id LIMIT 1), w.state) END AS report_state
      FROM work_orders w
), jobs AS (
    SELECT id AS work_order_id, shop_day(opened_at,:zone) AS day, 0 AS labour_minor,
           0 AS parts_minor, 0 AS parts_cost_minor, 0 AS adjustment_minor,
           0 AS billed_labour_minor FROM work_orders
     WHERE (:since IS NULL OR opened_at >= :since) AND (:until IS NULL OR opened_at < :until)
    UNION ALL
    SELECT work_order_id, day, value_minor, 0, 0, 0, 0 FROM booked
    UNION ALL
    SELECT work_order_id, day, 0, quantity * unit_price_minor, quantity * unit_cost_minor, 0, 0
      FROM fitted
    UNION ALL
    -- The lines above already include the full list price. Apply only the
    -- concession on a regular bill, and the net change on a credit or supplement.
    SELECT m.work_order_id, m.day, 0, 0, 0,
           CASE WHEN m.kind='credit' OR json_extract(a.payload,'$.original_invoice_id') IS NOT NULL
                THEN m.billed-m.tax
                WHEN m.kind='void' THEN q.discount_minor+q.covered_minor
                ELSE -q.discount_minor-q.covered_minor END,
           CASE WHEN m.kind='credit' OR json_extract(a.payload,'$.original_invoice_id') IS NOT NULL
                THEN 0 WHEN m.kind='void' THEN -q.labour_minor ELSE q.labour_minor END
      FROM movements m JOIN invoices i ON i.id=m.invoice_id
      JOIN quotations q ON q.id=i.quotation_id
      LEFT JOIN audit_log a ON a.entity='invoice' AND a.entity_id=i.id AND a.action='invoice.issue'
     WHERE m.kind IN ('invoice','void','credit')
)
"""


def projection(select: str) -> str:
    """Join a fixed report SELECT to the journal. Values are bound by movements()."""
    return MOVEMENTS + select


_LINES = projection("""

SELECT m.*, coalesce(r.amount_minor,0) AS matched,
       coalesce(p.paid_at=m.at,0) AS paired
  FROM movements m LEFT JOIN invoice_recoveries r
    ON m.kind = 'payment' AND m.id = r.payment_id AND m.at = r.recovered_at
  LEFT JOIN invoice_recoveries link ON m.kind='recovery' AND link.id=m.id
  LEFT JOIN invoice_payments p ON p.id=link.payment_id
 ORDER BY m.at, m.number,
          CASE m.kind WHEN 'invoice' THEN 0 WHEN 'write-off' THEN 1 WHEN 'refund' THEN 3
                      WHEN 'void' THEN 4 ELSE 2 END,
          substr(m.id,5), m.kind

""")


def boundary(value: str | None, zone: str) -> str | None:
    """Convert a calendar bound once. Internal rolling windows already pass instants."""
    if value is None or len(value) != 10:
        return value
    try:
        return to_iso(start_of_day(date.fromisoformat(value), zone))
    except ValueError as error:
        raise ValidationError("expected a date like 2026-03-04", value=value) from error


def missing_dates(database: Database, account: str | None = None) -> list[str]:
    return [
        f"{row['number']}: missing {row['event']} date in documents and audit trail"
        for row in database.query(
            """
            SELECT i.number, CASE WHEN i.issued_at IS NULL THEN 'issue' ELSE 'void' END AS event
              FROM invoices i JOIN work_orders w ON w.id = i.work_order_id
             WHERE i.state <> 'draft' AND (:account IS NULL OR w.customer_id = :account)
               AND (i.issued_at IS NULL OR (i.state = 'void' AND i.voided_at IS NULL))
            UNION ALL
            SELECT i.number, g.event FROM history_gaps g JOIN invoices i ON i.id=g.invoice_id
              JOIN work_orders w ON w.id=i.work_order_id
             WHERE :account IS NULL OR w.customer_id=:account
            """,
            {"account": account},
        )
    ]


def movements(
    database: Database,
    sql: str = _LINES,
    *,
    zone: str = "UTC",
    since: str | None = None,
    until: str | None = None,
    moment: str | None = None,
    account: str | None = None,
    **filters: str | None,
) -> list[sqlite3.Row]:
    """Read dated entries or a fixed aggregate over them, with one shop calendar."""
    problems = missing_dates(database, account)
    if problems:
        raise StorageError("money history is incomplete: " + problems[0], problems=problems)
    return database.query(
        sql,
        {
            "zone": zone,
            "since": boundary(since, zone),
            "until": boundary(until, zone),
            "moment": moment,
            "account": account,
            **filters,
        },
    )


def movement_report(sql: str) -> Callable[..., list[sqlite3.Row]]:
    """Bind a report projection to the shop that requested it."""

    def run(self: Any, **params: str | None) -> list[sqlite3.Row]:
        return movements(self._database, sql, zone=getattr(self, "zone", "UTC"), **params)

    return run
