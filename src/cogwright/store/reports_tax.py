"""Tax charged on issue, reversed on the day of a void or a credit."""

from __future__ import annotations

from cogwright.store.movements import movement_report, projection
from cogwright.store.reports_money import MoneyQueries

_TAX_BY_CUSTOMER_SQL = projection("""
SELECT c.code AS customer_code, c.name AS customer_name,
       sum(kind = 'invoice') AS invoices,
       sum(CASE WHEN kind = 'invoice' THEN tax ELSE 0 END) AS invoiced_minor,
       sum(kind = 'credit') AS notes,
       sum(CASE WHEN kind <> 'invoice' THEN -tax ELSE 0 END) AS credited_minor
  FROM movements m JOIN customers c ON c.id = m.customer_id
 WHERE kind IN ('invoice','void','credit')
 GROUP BY c.id ORDER BY sum(tax) DESC, c.code
""")

_TAX_BY_SITE_SQL = projection("""
SELECT c.code AS customer_code, s.code AS site_code, s.name AS site_name,
       sum(kind = 'invoice') AS invoices,
       sum(CASE WHEN kind = 'invoice' THEN tax ELSE 0 END) AS invoiced_minor,
       sum(kind = 'credit') AS notes,
       sum(CASE WHEN kind <> 'invoice' THEN -tax ELSE 0 END) AS credited_minor
  FROM movements m JOIN customers c ON c.id = m.customer_id JOIN sites s ON s.id = m.site_id
 WHERE kind IN ('invoice','void','credit')
 GROUP BY s.id ORDER BY sum(tax) DESC, c.code, s.code
""")

_TAX_BY_MONTH_SQL = projection("""
SELECT period AS month, currency, sum(tax) AS net_minor,
       sum(kind = 'invoice') AS invoices,
       sum(CASE WHEN kind = 'invoice' THEN tax ELSE 0 END) AS invoiced_minor,
       sum(kind = 'credit') AS notes,
       sum(CASE WHEN kind <> 'invoice' THEN -tax ELSE 0 END) AS credited_minor
  FROM movements WHERE kind IN ('invoice','void','credit')
 GROUP BY period, currency ORDER BY period DESC, currency
""")


class TaxQueries(MoneyQueries):
    tax_by_customer = movement_report(_TAX_BY_CUSTOMER_SQL)
    tax_by_site = movement_report(_TAX_BY_SITE_SQL)
    tax_by_month = movement_report(_TAX_BY_MONTH_SQL)
