"""What customers owe: bills unpaid, past their due date, or as they stood on a past day."""

from __future__ import annotations

from cogwright.store.database import Database
from cogwright.store.statements import statement

_UNPAID_INVOICES_AS_OF_SQL = """
SELECT i.number, c.code AS customer_code, c.name AS customer_name, i.due_at,
       i.total_minor
       - (coalesce((SELECT sum(p.amount_minor) FROM invoice_payments p
                     WHERE p.invoice_id = i.id AND p.paid_at <= ?), 0)
          - coalesce((SELECT sum(f.amount_minor) FROM invoice_refunds f
                       WHERE f.invoice_id = i.id AND f.refunded_at <= ?), 0))
       - coalesce((SELECT sum(n.amount_minor) FROM credit_notes n
                    WHERE n.invoice_id = i.id AND n.credited_at <= ?), 0)
       - (coalesce((SELECT sum(w.amount_minor) FROM invoice_write_offs w
                     WHERE w.invoice_id = i.id AND w.written_off_at <= ?), 0)
          - coalesce((SELECT sum(v.amount_minor) FROM invoice_recoveries v
                       WHERE v.invoice_id = i.id AND v.recovered_at <= ?), 0))
           AS outstanding_minor
  FROM invoices i
  JOIN work_orders w ON w.id = i.work_order_id
  JOIN customers c ON c.id = w.customer_id
 WHERE i.state <> 'void'
   AND i.issued_at IS NOT NULL
   AND i.issued_at <= ?
 ORDER BY i.due_at IS NULL, i.due_at, i.number
"""

_UNPAID_INVOICES_BY_SITE_SQL = """
SELECT b.number,
       c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       b.due_at,
       b.outstanding_minor AS due_minor
  FROM invoice_balances b
  JOIN customers c ON c.id = b.customer_id
  JOIN work_orders w ON w.id = b.work_order_id
  JOIN sites s ON s.id = w.site_id
 WHERE b.state IN ('issued', 'part_paid')
   AND b.outstanding_minor > 0
 ORDER BY b.due_at
"""

_UNPAID_INVOICES_BY_SITE_AS_OF_SQL = """
SELECT i.number,
       c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       i.due_at,
       i.total_minor
       - (coalesce((SELECT sum(p.amount_minor) FROM invoice_payments p
                     WHERE p.invoice_id = i.id AND p.paid_at <= ?), 0)
          - coalesce((SELECT sum(f.amount_minor) FROM invoice_refunds f
                       WHERE f.invoice_id = i.id AND f.refunded_at <= ?), 0))
       - coalesce((SELECT sum(n.amount_minor) FROM credit_notes n
                    WHERE n.invoice_id = i.id AND n.credited_at <= ?), 0)
       - (coalesce((SELECT sum(w.amount_minor) FROM invoice_write_offs w
                     WHERE w.invoice_id = i.id AND w.written_off_at <= ?), 0)
          - coalesce((SELECT sum(v.amount_minor) FROM invoice_recoveries v
                       WHERE v.invoice_id = i.id AND v.recovered_at <= ?), 0))
           AS due_minor
  FROM invoices i
  JOIN work_orders w ON w.id = i.work_order_id
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
 WHERE i.state <> 'void'
   AND i.issued_at IS NOT NULL
   AND i.issued_at <= ?
 ORDER BY i.due_at IS NULL, i.due_at, i.number
"""

_UNPAID_INVOICES_SQL = """
SELECT b.number, c.code AS customer_code, c.name AS customer_name, b.due_at,
       b.total_minor, b.paid_minor,
       b.outstanding_minor AS due_minor
  FROM invoice_balances b
  JOIN customers c ON c.id = b.customer_id
 WHERE b.state IN ('issued', 'part_paid')
   AND b.outstanding_minor > 0
 ORDER BY b.due_at
"""

_OVERDUE_INVOICES_SQL = """
SELECT b.number, b.due_at, b.total_minor, b.paid_minor,
       b.outstanding_minor AS due_minor
  FROM invoice_balances b
 WHERE b.state NOT IN ('void', 'credited', 'draft', 'paid')
   AND b.outstanding_minor > 0
   AND b.due_at IS NOT NULL
   AND b.due_at < ?
 ORDER BY b.due_at
"""

_OVERDUE_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS invoices,
       sum(b.outstanding_minor) AS due_minor,
       min(b.due_at) AS oldest_due_at
  FROM invoice_balances b
  JOIN customers c ON c.id = b.customer_id
  JOIN work_orders w ON w.id = b.work_order_id
  JOIN sites s ON s.id = w.site_id
 WHERE b.state NOT IN ('void', 'credited', 'draft', 'paid')
   AND b.outstanding_minor > 0
   AND b.due_at IS NOT NULL
   AND b.due_at < ?
 GROUP BY s.id
 ORDER BY due_minor DESC, c.code, s.code
"""

_OVERDUE_BY_CUSTOMER_SQL = """
SELECT c.code AS customer_code,
       c.name AS customer_name,
       count(*) AS invoices,
       sum(b.outstanding_minor) AS due_minor,
       min(b.due_at) AS oldest_due_at
  FROM invoice_balances b
  JOIN customers c ON c.id = b.customer_id
 WHERE b.state NOT IN ('void', 'credited', 'draft', 'paid')
   AND b.outstanding_minor > 0
   AND b.due_at IS NOT NULL
   AND b.due_at < ?
 GROUP BY c.id
 ORDER BY due_minor DESC, c.code
"""


_FORECAST_SQL = """
WITH open_bills AS (
    SELECT i.currency AS currency,
           i.due_at AS due_at,
           i.total_minor
           - (coalesce((SELECT sum(p.amount_minor) FROM invoice_payments p
                         WHERE p.invoice_id = i.id), 0)
              - coalesce((SELECT sum(f.amount_minor) FROM invoice_refunds f
                           WHERE f.invoice_id = i.id), 0))
           - coalesce((SELECT sum(n.amount_minor) FROM credit_notes n
                        WHERE n.invoice_id = i.id), 0)
           - (coalesce((SELECT sum(w.amount_minor) FROM invoice_write_offs w
                         WHERE w.invoice_id = i.id), 0)
              - coalesce((SELECT sum(v.amount_minor) FROM invoice_recoveries v
                           WHERE v.invoice_id = i.id), 0))
           AS outstanding_minor
      FROM invoices i
     WHERE i.state NOT IN ('void', 'draft')
       AND i.due_at IS NOT NULL
)
SELECT date(due_at, ?, 'weekday 0', '-6 days') AS week,
       currency,
       count(*) AS invoices,
       sum(outstanding_minor) AS due_minor
  FROM open_bills
 WHERE outstanding_minor > 0
   AND due_at >= ?
   AND due_at < ?
 GROUP BY week, currency
 ORDER BY week, currency
"""


_OVERDUE_FOR_CUSTOMER_SQL = """
SELECT b.number,
       b.due_at,
       b.outstanding_minor AS due_minor,
       c.code AS customer_code,
       c.name AS customer_name,
       c.currency
  FROM invoice_balances b
  JOIN customers c ON c.id = b.customer_id
 WHERE c.code = ?
   AND b.state NOT IN ('void', 'credited', 'draft', 'paid')
   AND b.outstanding_minor > 0
   AND b.due_at IS NOT NULL
   AND b.due_at < ?
 ORDER BY b.due_at, b.number
"""


_FORECAST_BY_CUSTOMER_SQL = """
WITH open_bills AS (
    SELECT wo.customer_id AS customer_id,
           i.currency AS currency,
           i.due_at AS due_at,
           i.total_minor
           - (coalesce((SELECT sum(p.amount_minor) FROM invoice_payments p
                         WHERE p.invoice_id = i.id), 0)
              - coalesce((SELECT sum(f.amount_minor) FROM invoice_refunds f
                           WHERE f.invoice_id = i.id), 0))
           - coalesce((SELECT sum(n.amount_minor) FROM credit_notes n
                        WHERE n.invoice_id = i.id), 0)
           - (coalesce((SELECT sum(w.amount_minor) FROM invoice_write_offs w
                         WHERE w.invoice_id = i.id), 0)
              - coalesce((SELECT sum(v.amount_minor) FROM invoice_recoveries v
                           WHERE v.invoice_id = i.id), 0))
           AS outstanding_minor
      FROM invoices i
      JOIN work_orders wo ON wo.id = i.work_order_id
     WHERE i.state NOT IN ('void', 'draft')
       AND i.due_at IS NOT NULL
)
SELECT c.code AS customer_code,
       c.name AS customer_name,
       o.currency AS currency,
       count(*) AS invoices,
       sum(o.outstanding_minor) AS due_minor
  FROM open_bills o
  JOIN customers c ON c.id = o.customer_id
 WHERE o.outstanding_minor > 0
   AND o.due_at >= ?
   AND o.due_at < ?
 GROUP BY c.code, c.name, o.currency
 ORDER BY sum(o.outstanding_minor) DESC, c.code
"""


_FORECAST_BY_SITE_SQL = """
WITH open_bills AS (
    SELECT wo.site_id AS site_id,
           i.currency AS currency,
           i.due_at AS due_at,
           i.total_minor
           - (coalesce((SELECT sum(p.amount_minor) FROM invoice_payments p
                         WHERE p.invoice_id = i.id), 0)
              - coalesce((SELECT sum(f.amount_minor) FROM invoice_refunds f
                           WHERE f.invoice_id = i.id), 0))
           - coalesce((SELECT sum(n.amount_minor) FROM credit_notes n
                        WHERE n.invoice_id = i.id), 0)
           - (coalesce((SELECT sum(w.amount_minor) FROM invoice_write_offs w
                         WHERE w.invoice_id = i.id), 0)
              - coalesce((SELECT sum(v.amount_minor) FROM invoice_recoveries v
                           WHERE v.invoice_id = i.id), 0))
           AS outstanding_minor
      FROM invoices i
      JOIN work_orders wo ON wo.id = i.work_order_id
     WHERE i.state NOT IN ('void', 'draft')
       AND i.due_at IS NOT NULL
)
SELECT s.code AS site_code,
       c.code AS customer_code,
       o.currency AS currency,
       count(*) AS invoices,
       sum(o.outstanding_minor) AS due_minor
  FROM open_bills o
  JOIN sites s ON s.id = o.site_id
  JOIN customers c ON c.id = s.customer_id
 WHERE o.outstanding_minor > 0
   AND o.due_at >= ?
   AND o.due_at < ?
 GROUP BY s.code, c.code, o.currency
 ORDER BY sum(o.outstanding_minor) DESC, s.code
"""


class ReceivableQueries:
    """What customers owe: bills unpaid, past their due date, or as they stood on a past day."""

    unpaid_invoices_as_of = statement(
        _UNPAID_INVOICES_AS_OF_SQL,
        lambda moment: (
            moment,
            moment,
            moment,
            moment,
            moment,
            moment,
        ),
        "What was owed on a past day, rebuilt from the movements dated up to it.",
    )

    unpaid_invoices_by_site = statement(
        _UNPAID_INVOICES_BY_SITE_SQL,
        lambda: (),
        "Invoices with money still owed, with the site each one was written for.",
    )

    unpaid_invoices_by_site_as_of = statement(
        _UNPAID_INVOICES_BY_SITE_AS_OF_SQL,
        lambda moment: (
            moment,
            moment,
            moment,
            moment,
            moment,
            moment,
        ),
        "What each site owed on a past day, rebuilt from the movements dated up to it.",
    )

    forecast_by_site = statement(
        _FORECAST_BY_SITE_SQL,
        lambda start, end: (start, end),
        "Money due to arrive in the window, grouped by the site the work was done at.",
    )

    forecast_by_customer = statement(
        _FORECAST_BY_CUSTOMER_SQL,
        lambda start, end: (start, end),
        "Money due to arrive in the window, grouped by the account that owes it.",
    )

    overdue_for_customer = statement(
        _OVERDUE_FOR_CUSTOMER_SQL,
        lambda customer_code, today: (customer_code, today),
        "The bills one account has past their due date, oldest first.",
    )

    forecast = statement(
        _FORECAST_SQL,
        lambda shift, start, end: (shift, start, end),
        "Money due to arrive in the window, grouped by the week it falls due.",
    )

    unpaid_invoices = statement(
        _UNPAID_INVOICES_SQL, lambda: (), "Invoices with money still owed, whatever their due date."
    )

    overdue_invoices = statement(
        _OVERDUE_INVOICES_SQL,
        lambda today: (today,),
        "Invoices past their due date with money still owed.",
    )

    overdue_by_site = statement(
        _OVERDUE_BY_SITE_SQL,
        lambda today: (today,),
        "The overdue book per site, the biggest debt first.",
    )

    overdue_by_customer = statement(
        _OVERDUE_BY_CUSTOMER_SQL,
        lambda today: (today,),
        "The overdue book per account: how many bills, how much, and how late the oldest is.",
    )

    def __init__(self, database: Database) -> None:
        self._database = database
