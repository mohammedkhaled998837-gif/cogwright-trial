"""The money queries: what is owed, what was given up and what came back.

Split from the operational queries because these are the ones an accountant reads, and
because they share one idea - a balance is rebuilt from the movements dated up to a
moment, never read off a stored total.
"""

from __future__ import annotations

from cogwright.store.reports_writeoff_queries import WriteOffQueries
from cogwright.store.statements import statement

_BOOK_BY_CUSTOMER_SQL = """
WITH owed AS (
    SELECT b.customer_id, b.currency,
           sum(b.outstanding_minor) AS outstanding_minor,
           count(*) AS invoices
      FROM invoice_balances b
     WHERE b.state IN ('issued', 'part_paid') AND b.outstanding_minor > 0
     GROUP BY b.customer_id, b.currency
), given_up AS (
    SELECT o.customer_id, w.currency, sum(w.amount_minor) AS written_off_minor,
           count(*) AS write_offs
      FROM invoice_write_offs w
      JOIN invoices i ON i.id = w.invoice_id
      JOIN work_orders o ON o.id = i.work_order_id
     WHERE (? IS NULL OR w.written_off_at >= ?)
       AND (? IS NULL OR w.written_off_at < ?)
     GROUP BY o.customer_id, w.currency
), came_back AS (
    SELECT o.customer_id, r.currency, sum(r.amount_minor) AS recovered_minor,
           count(*) AS recoveries
      FROM invoice_recoveries r
      JOIN invoices i ON i.id = r.invoice_id
      JOIN work_orders o ON o.id = i.work_order_id
     WHERE (? IS NULL OR r.recovered_at >= ?)
       AND (? IS NULL OR r.recovered_at < ?)
     GROUP BY o.customer_id, r.currency
)
SELECT c.code AS customer_code,
       coalesce(o.currency, g.currency, b.currency) AS currency,
       coalesce(o.invoices, 0) AS invoices,
       coalesce(o.outstanding_minor, 0) AS outstanding_minor,
       coalesce(g.write_offs, 0) AS write_offs,
       coalesce(g.written_off_minor, 0) AS written_off_minor,
       coalesce(b.recoveries, 0) AS recoveries,
       coalesce(b.recovered_minor, 0) AS recovered_minor
  FROM customers c
  LEFT JOIN owed o ON o.customer_id = c.id
  LEFT JOIN given_up g ON g.customer_id = c.id
  LEFT JOIN came_back b ON b.customer_id = c.id
 WHERE o.customer_id IS NOT NULL
    OR g.customer_id IS NOT NULL
    OR b.customer_id IS NOT NULL
 ORDER BY coalesce(o.outstanding_minor, 0) DESC,
          coalesce(g.written_off_minor, 0) DESC, c.code
"""

_REVENUE_BY_MONTH_SQL = """
SELECT substr(i.issued_at, 1, 7) AS month,
       i.currency,
       count(*) AS invoices,
       sum(i.total_minor) AS invoiced_minor,
       sum(i.tax_minor) AS tax_minor
  FROM invoices i
 WHERE i.state <> 'void'
   AND i.issued_at IS NOT NULL
   AND (? IS NULL OR i.issued_at >= ?)
   AND (? IS NULL OR i.issued_at < ?)
 GROUP BY month, i.currency
 ORDER BY month DESC, i.currency
"""

_COLLECTIONS_BY_MONTH_SQL = """
SELECT substr(c.chased_at, 1, 7) AS month,
       count(*) AS notices,
       count(DISTINCT c.invoice_id) AS invoices,
       sum(c.outstanding_minor) AS chased_minor
  FROM invoice_chases c
 WHERE (? IS NULL OR c.chased_at >= ?)
   AND (? IS NULL OR c.chased_at < ?)
 GROUP BY month
 ORDER BY month DESC
"""

_CHASES_BY_CUSTOMER_SQL = """
SELECT cus.code AS customer_code,
       cus.name AS customer_name,
       count(*) AS notices,
       count(DISTINCT c.invoice_id) AS invoices,
       max(c.chased_at) AS last_chased_at,
       sum(c.outstanding_minor) AS chased_minor
  FROM invoice_chases c
  JOIN invoices i ON i.id = c.invoice_id
  JOIN work_orders w ON w.id = i.work_order_id
  JOIN customers cus ON cus.id = w.customer_id
 WHERE (? IS NULL OR c.chased_at >= ?)
   AND (? IS NULL OR c.chased_at < ?)
 GROUP BY cus.id
 ORDER BY notices DESC, chased_minor DESC, cus.code
"""

_CHASES_BY_SITE_SQL = """
SELECT cus.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS notices,
       count(DISTINCT c.invoice_id) AS invoices,
       max(c.chased_at) AS last_chased_at,
       sum(c.outstanding_minor) AS chased_minor
  FROM invoice_chases c
  JOIN invoices i ON i.id = c.invoice_id
  JOIN work_orders w ON w.id = i.work_order_id
  JOIN customers cus ON cus.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
 WHERE (? IS NULL OR c.chased_at >= ?)
   AND (? IS NULL OR c.chased_at < ?)
 GROUP BY s.id
 ORDER BY notices DESC, chased_minor DESC, cus.code, s.code
"""

_CREDIT_POSITIONS_SQL = """
SELECT c.code AS customer_code,
       c.name AS customer_name,
       c.currency,
       c.credit_limit_minor,
       coalesce((SELECT sum(b.outstanding_minor) FROM invoice_balances b
                  WHERE b.customer_id = c.id
                    AND b.state IN ('issued', 'part_paid')
                    AND b.outstanding_minor > 0), 0) AS open_minor,
       (SELECT count(*) FROM invoice_balances b
         WHERE b.customer_id = c.id
           AND b.state IN ('issued', 'part_paid')
           AND b.outstanding_minor > 0) AS open_invoices
  FROM customers c
 WHERE c.credit_limit_minor IS NOT NULL
 ORDER BY (c.credit_limit_minor
           - coalesce((SELECT sum(b.outstanding_minor) FROM invoice_balances b
                        WHERE b.customer_id = c.id
                          AND b.state IN ('issued', 'part_paid')
                          AND b.outstanding_minor > 0), 0)) ASC,
          c.code
"""


_CREDIT_NOTES_SQL = """
SELECT n.credited_at AS credited_at,
       n.reason AS reason,
       n.currency AS currency,
       n.amount_minor AS amount_minor,
       i.number AS invoice_number,
       c.code AS customer_code
  FROM credit_notes n
  JOIN invoices i ON i.id = n.invoice_id
  JOIN work_orders w ON w.id = i.work_order_id
  JOIN customers c ON c.id = w.customer_id
 WHERE (? IS NULL OR n.credited_at >= ?)
   AND (? IS NULL OR n.credited_at < ?)
 ORDER BY n.credited_at DESC, n.id
"""


_CREDIT_REASONS_SQL = """
SELECT n.reason AS reason,
       count(*) AS notes,
       sum(n.amount_minor) AS credited_minor,
       n.currency AS currency
  FROM credit_notes n
 WHERE (? IS NULL OR n.credited_at >= ?)
   AND (? IS NULL OR n.credited_at < ?)
 GROUP BY n.reason, n.currency
 ORDER BY sum(n.amount_minor) DESC, n.reason
"""


_CREDIT_NOTES_BY_CUSTOMER_SQL = """
SELECT c.code AS customer_code,
       c.name AS customer_name,
       count(*) AS notes,
       sum(n.amount_minor) AS credited_minor,
       n.currency AS currency
  FROM credit_notes n
  JOIN invoices i ON i.id = n.invoice_id
  JOIN work_orders w ON w.id = i.work_order_id
  JOIN customers c ON c.id = w.customer_id
 WHERE (? IS NULL OR n.credited_at >= ?)
   AND (? IS NULL OR n.credited_at < ?)
 GROUP BY c.code, c.name, n.currency
 ORDER BY sum(n.amount_minor) DESC, c.code
"""


_CREDIT_MONTHS_SQL = """
SELECT strftime('%Y-%m', n.credited_at, ?) AS month,
       count(*) AS notes,
       sum(n.amount_minor) AS credited_minor,
       n.currency AS currency
  FROM credit_notes n
 WHERE (? IS NULL OR n.credited_at >= ?)
   AND (? IS NULL OR n.credited_at < ?)
 GROUP BY month, n.currency
 ORDER BY month DESC, n.currency
"""


class MoneyQueries(WriteOffQueries):
    """Read-only aggregates over the book."""

    credit_months = statement(
        _CREDIT_MONTHS_SQL,
        lambda shift, since, until: (shift, since, since, until, until),
        "Money given back on bills, added up by the month the shop gave it back.",
    )

    credit_notes_by_customer = statement(
        _CREDIT_NOTES_BY_CUSTOMER_SQL,
        lambda since, until: (since, since, until, until),
        "Money given back on bills, grouped by the account it was given back to.",
    )

    credit_reasons = statement(
        _CREDIT_REASONS_SQL,
        lambda since, until: (since, since, until, until),
        "Money given back on bills, grouped by the reason the shop gave it back for.",
    )

    credit_notes = statement(
        _CREDIT_NOTES_SQL,
        lambda since, until: (since, since, until, until),
        "Every credit note the shop issued, newest first, with the reason it gave.",
    )

    book_by_customer = statement(
        _BOOK_BY_CUSTOMER_SQL,
        lambda since, until: (since, since, until, until, since, since, until, until),
        "The money book per account: owed now, given up and recovered over one window.",
    )

    revenue_by_month = statement(
        _REVENUE_BY_MONTH_SQL,
        lambda since=None, until=None: (since, since, until, until),
        "What was invoiced each month, by the month the bill was issued.",
    )

    collections_by_month = statement(
        _COLLECTIONS_BY_MONTH_SQL,
        lambda since=None, until=None: (since, since, until, until),
        "Notices sent each month, and how many bills they went out about.",
    )

    chases_by_customer = statement(
        _CHASES_BY_CUSTOMER_SQL,
        lambda since=None, until=None: (since, since, until, until),
        "Notices sent per account in the window, and how many different bills they went out about.",
    )

    chases_by_site = statement(
        _CHASES_BY_SITE_SQL,
        lambda since=None, until=None: (since, since, until, until),
        "Notices sent per site in the window, and how many different bills they went about.",
    )

    credit_positions = statement(
        _CREDIT_POSITIONS_SQL,
        lambda: (),
        "Each account's open balance beside the limit it was given.",
    )
