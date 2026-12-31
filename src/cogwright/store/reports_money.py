"""The money queries: what is owed, what was given up and what came back.

Split from the operational queries because these are the ones an accountant reads, and
because they share one idea - a balance is rebuilt from the movements dated up to a
moment, never read off a stored total.
"""

from __future__ import annotations

from cogwright.store.movements import movement_report, projection
from cogwright.store.reports_writeoff_queries import WriteOffQueries
from cogwright.store.statements import statement

_BOOK_BY_CUSTOMER_SQL = projection("""
, losses AS (
    SELECT customer_id, sum(kind = 'write-off') AS write_offs,
           sum(max(loss,0)) AS written_off_minor,
           sum(kind = 'recovery') AS recoveries, sum(max(-loss,0)) AS recovered_minor
      FROM movements WHERE loss <> 0 GROUP BY customer_id
), owed AS (
    SELECT customer_id, count(*) AS invoices, sum(outstanding_minor) AS outstanding_minor
      FROM balances WHERE outstanding_minor > 0 GROUP BY customer_id
)
SELECT c.code AS customer_code, c.currency, coalesce(o.invoices,0) AS invoices,
       coalesce(o.outstanding_minor,0) AS outstanding_minor,
       coalesce(l.write_offs,0) AS write_offs, coalesce(l.written_off_minor,0) AS written_off_minor,
       coalesce(l.recoveries,0) AS recoveries, coalesce(l.recovered_minor,0) AS recovered_minor
  FROM customers c LEFT JOIN owed o ON o.customer_id = c.id
  LEFT JOIN losses l ON l.customer_id = c.id
 WHERE o.customer_id IS NOT NULL OR l.customer_id IS NOT NULL
 ORDER BY outstanding_minor DESC, written_off_minor DESC, c.code
""")

_REVENUE_BY_MONTH_SQL = projection("""
SELECT period AS month, currency, sum(kind = 'invoice') AS invoices,
       sum(billed) AS invoiced_minor, sum(tax) AS tax_minor
  FROM movements
 WHERE kind IN ('invoice','credit','void') AND NOT cancelled_same_day
 GROUP BY period, currency ORDER BY period DESC, currency
""")

_CREDIT_NOTES_SQL = projection("""
SELECT m.at AS credited_at, reason, m.currency, amount_minor, m.number AS invoice_number,
       c.code AS customer_code
  FROM movements m JOIN customers c ON c.id = m.customer_id
 WHERE kind = 'credit' ORDER BY at DESC, m.id
""")

_CREDIT_REASONS_SQL = projection("""
SELECT reason, count(*) AS notes, sum(amount_minor) AS credited_minor, currency
  FROM movements WHERE kind = 'credit' GROUP BY reason, currency
 ORDER BY credited_minor DESC, reason
""")

_CREDIT_NOTES_BY_CUSTOMER_SQL = projection("""
SELECT c.code AS customer_code, c.name AS customer_name, m.currency, count(*) AS notes,
       sum(amount_minor) AS credited_minor
  FROM movements m JOIN customers c ON c.id = m.customer_id
 WHERE kind = 'credit' GROUP BY c.id, m.currency ORDER BY credited_minor DESC, c.code
""")

_CREDIT_MONTHS_SQL = projection("""
SELECT period AS month, count(*) AS notes, sum(amount_minor) AS credited_minor, currency
  FROM movements WHERE kind = 'credit' GROUP BY period, currency ORDER BY period DESC, currency
""")

_COLLECTIONS_BY_MONTH_SQL = projection("""
SELECT substr(shop_day(c.chased_at, :zone), 1, 7) AS month,
       count(*) AS notices,
       count(DISTINCT c.invoice_id) AS invoices,
       sum(c.outstanding_minor) AS chased_minor
  FROM invoice_chases c
 WHERE (:since IS NULL OR c.chased_at >= :since)
   AND (:until IS NULL OR c.chased_at < :until)
 GROUP BY month
 ORDER BY month DESC
""")

_CHASES_BY_CUSTOMER_SQL = projection("""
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
 WHERE (:since IS NULL OR c.chased_at >= :since)
   AND (:until IS NULL OR c.chased_at < :until)
 GROUP BY cus.id
 ORDER BY notices DESC, chased_minor DESC, cus.code
""")

_CHASES_BY_SITE_SQL = projection("""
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
 WHERE (:since IS NULL OR c.chased_at >= :since)
   AND (:until IS NULL OR c.chased_at < :until)
 GROUP BY s.id
 ORDER BY notices DESC, chased_minor DESC, cus.code, s.code
""")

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


class MoneyQueries(WriteOffQueries):
    """Read-only aggregates over the book."""

    close_charges = movement_report(
        projection("""
        SELECT kind, count(*) AS documents, sum(amount_minor) AS amount
          FROM movements WHERE kind IN ('invoice','void','credit') GROUP BY kind
    """)
    )
    book_by_customer = movement_report(_BOOK_BY_CUSTOMER_SQL)
    revenue_by_month = movement_report(_REVENUE_BY_MONTH_SQL)
    credit_notes = movement_report(_CREDIT_NOTES_SQL)
    credit_reasons = movement_report(_CREDIT_REASONS_SQL)
    credit_notes_by_customer = movement_report(_CREDIT_NOTES_BY_CUSTOMER_SQL)
    credit_months = movement_report(_CREDIT_MONTHS_SQL)

    collections_by_month = movement_report(_COLLECTIONS_BY_MONTH_SQL)

    chases_by_customer = movement_report(_CHASES_BY_CUSTOMER_SQL)

    chases_by_site = movement_report(_CHASES_BY_SITE_SQL)

    credit_positions = statement(
        _CREDIT_POSITIONS_SQL,
        lambda: (),
        "Each account's open balance beside the limit it was given.",
    )
