"""The write-off and recovery queries: money the shop gave up on, and money that came back.

Split from the rest of the money queries because these two are the only ones that read a debt
after it stopped being owed: a write-off is a decision, and a recovery is that decision being
partly undone, so both are counted by the day they happened rather than by the bill's date.
"""

from __future__ import annotations

from cogwright.store.reports import ReportQueries
from cogwright.store.statements import statement

_WRITTEN_OFF_INVOICES_SQL = """
SELECT b.number, c.code AS customer_code, b.total_minor, b.written_off_minor,
       b.outstanding_minor, b.due_at,
       (SELECT max(w.written_off_at) FROM invoice_write_offs w
         WHERE w.invoice_id = b.invoice_id) AS written_off_at
  FROM invoice_balances b
  JOIN customers c ON c.id = b.customer_id
 WHERE b.written_off_minor > 0
   AND (? IS NULL OR (SELECT max(w.written_off_at) FROM invoice_write_offs w
                       WHERE w.invoice_id = b.invoice_id) >= ?)
   AND (? IS NULL OR (SELECT max(w.written_off_at) FROM invoice_write_offs w
                       WHERE w.invoice_id = b.invoice_id) < ?)
 ORDER BY b.due_at IS NULL, b.due_at, b.number
"""

_WRITTEN_OFF_TOTALS_SQL = """
SELECT c.code AS customer_code, w.currency,
       count(*) AS write_offs,
       sum(w.amount_minor) AS written_off_minor,
       max(w.written_off_at) AS last_written_off_at
  FROM invoice_write_offs w
  JOIN invoices i ON i.id = w.invoice_id
  JOIN work_orders o ON o.id = i.work_order_id
  JOIN customers c ON c.id = o.customer_id
 WHERE (? IS NULL OR w.written_off_at >= ?)
 GROUP BY c.code, w.currency
 ORDER BY sum(w.amount_minor) DESC, c.code
"""

_WRITTEN_OFF_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS write_offs,
       sum(w.amount_minor) AS written_off_minor,
       max(w.written_off_at) AS last_written_off_at
  FROM invoice_write_offs w
  JOIN invoices i ON i.id = w.invoice_id
  JOIN work_orders o ON o.id = i.work_order_id
  JOIN customers c ON c.id = o.customer_id
  JOIN sites s ON s.id = o.site_id
 WHERE (? IS NULL OR w.written_off_at >= ?)
   AND (? IS NULL OR w.written_off_at < ?)
 GROUP BY s.id
 ORDER BY sum(w.amount_minor) DESC, c.code, s.code
"""

_RECOVERIES_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS recoveries,
       sum(r.amount_minor) AS recovered_minor,
       max(r.recovered_at) AS last_recovered_at
  FROM invoice_recoveries r
  JOIN invoices i ON i.id = r.invoice_id
  JOIN work_orders o ON o.id = i.work_order_id
  JOIN customers c ON c.id = o.customer_id
  JOIN sites s ON s.id = o.site_id
 WHERE (? IS NULL OR r.recovered_at >= ?)
   AND (? IS NULL OR r.recovered_at < ?)
 GROUP BY s.id
 ORDER BY sum(r.amount_minor) DESC, c.code, s.code
"""

_WRITE_OFFS_BY_MONTH_SQL = """
SELECT substr(w.written_off_at, 1, 7) AS month,
       w.currency,
       count(*) AS write_offs,
       sum(w.amount_minor) AS written_off_minor
  FROM invoice_write_offs w
 WHERE (? IS NULL OR w.written_off_at >= ?)
   AND (? IS NULL OR w.written_off_at < ?)
 GROUP BY month, w.currency
 ORDER BY month DESC, w.currency
"""

_RECOVERY_TOTALS_SQL = """
SELECT c.code AS customer_code, r.currency,
       count(*) AS recoveries,
       sum(r.amount_minor) AS recovered_minor,
       max(r.recovered_at) AS last_recovered_at
  FROM invoice_recoveries r
  JOIN invoices i ON i.id = r.invoice_id
  JOIN work_orders o ON o.id = i.work_order_id
  JOIN customers c ON c.id = o.customer_id
 WHERE (? IS NULL OR r.recovered_at >= ?)
   AND (? IS NULL OR r.recovered_at < ?)
 GROUP BY c.code, r.currency
 ORDER BY sum(r.amount_minor) DESC, c.code
"""

_RECOVERIES_BY_MONTH_SQL = """
SELECT substr(r.recovered_at, 1, 7) AS month,
       r.currency,
       count(*) AS recoveries,
       sum(r.amount_minor) AS recovered_minor
  FROM invoice_recoveries r
 WHERE (? IS NULL OR r.recovered_at >= ?)
   AND (? IS NULL OR r.recovered_at < ?)
 GROUP BY month, r.currency
 ORDER BY month DESC, r.currency
"""

_RECOVERIES_WITH_DUE_DATES_SQL = """
SELECT r.id, r.amount_minor, r.recovered_at, i.due_at, i.number
  FROM invoice_recoveries r
  JOIN invoices i ON i.id = r.invoice_id
 ORDER BY r.recovered_at, r.id
"""

_WRITE_OFF_NET_SQL = """
WITH given_up AS (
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
       coalesce(g.currency, b.currency) AS currency,
       coalesce(g.write_offs, 0) AS write_offs,
       coalesce(g.written_off_minor, 0) AS written_off_minor,
       coalesce(b.recoveries, 0) AS recoveries,
       coalesce(b.recovered_minor, 0) AS recovered_minor
  FROM customers c
  LEFT JOIN given_up g ON g.customer_id = c.id
  LEFT JOIN came_back b
         ON b.customer_id = c.id
        AND (g.customer_id IS NULL OR b.currency = g.currency)
 WHERE g.customer_id IS NOT NULL OR b.customer_id IS NOT NULL
 ORDER BY coalesce(g.written_off_minor, 0) DESC, c.code
"""


_WRITE_OFFS_BY_REASON_SQL = """
SELECT w.reason AS reason,
       count(*) AS write_offs,
       sum(w.amount_minor) AS written_off_minor,
       w.currency AS currency
  FROM invoice_write_offs w
 WHERE (? IS NULL OR w.written_off_at >= ?)
   AND (? IS NULL OR w.written_off_at < ?)
 GROUP BY w.reason, w.currency
 ORDER BY sum(w.amount_minor) DESC, w.reason
"""


class WriteOffQueries(ReportQueries):
    """Read-only aggregates over written-off debt and the money recovered on it."""

    written_off_invoices = statement(
        _WRITTEN_OFF_INVOICES_SQL,
        lambda since=None, until=None: (since, since, until, until),
        "Bills the shop has given up on, with what it gave up and what is still owed.",
    )

    written_off_totals = statement(
        _WRITTEN_OFF_TOTALS_SQL,
        lambda since: (since, since),
        "What each account has had written off, newest decision first.",
    )

    written_off_by_site = statement(
        _WRITTEN_OFF_BY_SITE_SQL,
        lambda since=None, until=None: (since, since, until, until),
        "What each site has had written off, the biggest decision first.",
    )

    recoveries_by_site = statement(
        _RECOVERIES_BY_SITE_SQL,
        lambda since=None, until=None: (since, since, until, until),
        "Money that came back per site, the biggest recovery first.",
    )

    write_offs_by_reason = statement(
        _WRITE_OFFS_BY_REASON_SQL,
        lambda since, until: (since, since, until, until),
        "The money given up, grouped by the reason the shop gave it up for.",
    )

    write_offs_by_month = statement(
        _WRITE_OFFS_BY_MONTH_SQL,
        lambda since=None, until=None: (since, since, until, until),
        "What the shop gave up on each month, by the month of the decision.",
    )

    recovery_totals = statement(
        _RECOVERY_TOTALS_SQL,
        lambda since=None, until=None: (since, since, until, until),
        "What came back after the shop gave up, per account, newest first.",
    )

    recoveries_by_month = statement(
        _RECOVERIES_BY_MONTH_SQL,
        lambda since=None, until=None: (since, since, until, until),
        "What came back each month, by the month the money arrived.",
    )

    recoveries_with_due_dates = statement(
        _RECOVERIES_WITH_DUE_DATES_SQL,
        lambda: (),
        "Every recovery, with the due date of the bill it came against.",
    )

    write_off_net = statement(
        _WRITE_OFF_NET_SQL,
        lambda since, until: (since, since, until, until, since, since, until, until),
        "What each account had written off and what it paid back, over one window.",
    )
