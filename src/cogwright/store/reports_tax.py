"""The tax queries: what was charged as tax, and what was given back.

Tax is a movement like cash but it never reaches the shop's account: it is collected for the
tax office and paid on, so it is read on the bill's issue date and never on the day it was paid.
"""

from __future__ import annotations

from cogwright.store.reports_money import MoneyQueries
from cogwright.store.statements import statement

_TAX_BY_CUSTOMER_SQL = """
WITH charged AS (
    SELECT w.customer_id AS customer_id,
           count(*) AS invoices,
           sum(i.tax_minor) AS invoiced_minor
      FROM invoices i
      JOIN work_orders w ON w.id = i.work_order_id
     WHERE i.state <> 'void'
       AND (? IS NULL OR i.issued_at >= ?)
       AND (? IS NULL OR i.issued_at < ?)
     GROUP BY w.customer_id
), credited AS (
    SELECT w.customer_id AS customer_id,
           count(*) AS notes,
           sum(n.tax_minor) AS credited_minor
      FROM credit_notes n
      JOIN invoices i ON i.id = n.invoice_id
      JOIN work_orders w ON w.id = i.work_order_id
     WHERE i.state <> 'void'
       AND (? IS NULL OR i.issued_at >= ?)
       AND (? IS NULL OR i.issued_at < ?)
     GROUP BY w.customer_id
), accounts AS (
    SELECT customer_id FROM charged
    UNION
    SELECT customer_id FROM credited
)
SELECT c.code AS customer_code,
       c.name AS customer_name,
       coalesce(ch.invoices, 0) AS invoices,
       coalesce(ch.invoiced_minor, 0) AS invoiced_minor,
       coalesce(cr.notes, 0) AS notes,
       coalesce(cr.credited_minor, 0) AS credited_minor
  FROM accounts a
  JOIN customers c ON c.id = a.customer_id
  LEFT JOIN charged ch ON ch.customer_id = a.customer_id
  LEFT JOIN credited cr ON cr.customer_id = a.customer_id
 ORDER BY (coalesce(ch.invoiced_minor, 0) - coalesce(cr.credited_minor, 0)) DESC,
          c.code
"""

_TAX_BY_SITE_SQL = """
WITH charged AS (
    SELECT w.site_id AS site_id,
           count(*) AS invoices,
           sum(i.tax_minor) AS invoiced_minor
      FROM invoices i
      JOIN work_orders w ON w.id = i.work_order_id
     WHERE i.state <> 'void'
       AND (? IS NULL OR i.issued_at >= ?)
       AND (? IS NULL OR i.issued_at < ?)
     GROUP BY w.site_id
), credited AS (
    SELECT w.site_id AS site_id,
           count(*) AS notes,
           sum(n.tax_minor) AS credited_minor
      FROM credit_notes n
      JOIN invoices i ON i.id = n.invoice_id
      JOIN work_orders w ON w.id = i.work_order_id
     WHERE i.state <> 'void'
       AND (? IS NULL OR i.issued_at >= ?)
       AND (? IS NULL OR i.issued_at < ?)
     GROUP BY w.site_id
), places AS (
    SELECT site_id FROM charged
    UNION
    SELECT site_id FROM credited
)
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       coalesce(ch.invoices, 0) AS invoices,
       coalesce(ch.invoiced_minor, 0) AS invoiced_minor,
       coalesce(cr.notes, 0) AS notes,
       coalesce(cr.credited_minor, 0) AS credited_minor
  FROM places p
  JOIN sites s ON s.id = p.site_id
  JOIN customers c ON c.id = s.customer_id
  LEFT JOIN charged ch ON ch.site_id = p.site_id
  LEFT JOIN credited cr ON cr.site_id = p.site_id
 ORDER BY (coalesce(ch.invoiced_minor, 0) - coalesce(cr.credited_minor, 0)) DESC,
          c.code, s.code
"""

_TAX_BY_MONTH_SQL = """
WITH charged AS (
    SELECT substr(i.issued_at, 1, 7) AS month,
           i.currency,
           count(*) AS invoices,
           sum(i.tax_minor) AS invoiced_minor
      FROM invoices i
     WHERE i.state <> 'void'
       AND (? IS NULL OR i.issued_at >= ?)
       AND (? IS NULL OR i.issued_at < ?)
     GROUP BY month, i.currency
), credited AS (
    SELECT substr(i.issued_at, 1, 7) AS month,
           i.currency,
           count(*) AS notes,
           sum(n.tax_minor) AS credited_minor
      FROM credit_notes n
      JOIN invoices i ON i.id = n.invoice_id
     WHERE i.state <> 'void'
       AND (? IS NULL OR i.issued_at >= ?)
       AND (? IS NULL OR i.issued_at < ?)
     GROUP BY month, i.currency
), months AS (
    SELECT month, currency FROM charged
    UNION
    SELECT month, currency FROM credited
)
SELECT m.month,
       m.currency,
       coalesce(c.invoices, 0) AS invoices,
       coalesce(c.invoiced_minor, 0) AS invoiced_minor,
       coalesce(r.notes, 0) AS notes,
       coalesce(r.credited_minor, 0) AS credited_minor,
       coalesce(c.invoiced_minor, 0) - coalesce(r.credited_minor, 0) AS net_minor
  FROM months m
  LEFT JOIN charged c ON c.month = m.month AND c.currency = m.currency
  LEFT JOIN credited r ON r.month = m.month AND r.currency = m.currency
 ORDER BY m.month DESC, m.currency
"""


class TaxQueries(MoneyQueries):
    """Read-only aggregates over tax charged and tax credited."""

    tax_by_site = statement(
        _TAX_BY_SITE_SQL,
        lambda since, until: (since, since, until, until, since, since, until, until),
        "Tax charged and credited per site, on the bills issued in the window.",
    )

    tax_by_customer = statement(
        _TAX_BY_CUSTOMER_SQL,
        lambda since, until: (since, since, until, until, since, since, until, until),
        "Tax charged and credited per account, on the bills issued in the window.",
    )

    tax_by_month = statement(
        _TAX_BY_MONTH_SQL,
        lambda since, until: (since, since, until, until, since, since, until, until),
        "Tax charged and tax credited back, per month of the bill's issue date.",
    )
