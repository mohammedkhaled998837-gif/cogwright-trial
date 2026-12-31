"""Refunds by shop date, address, account and reason."""

from __future__ import annotations

from cogwright.store.movements import projection

_REFUNDS_SQL = projection("""
SELECT m.at AS refunded_at, m.currency, amount_minor, reason, actor,
       m.number AS invoice_number, c.code AS customer_code
  FROM movements m JOIN customers c ON c.id = m.customer_id
 WHERE kind = 'refund' ORDER BY at DESC, m.id DESC
""")

_REFUNDS_BY_MONTH_SQL = projection("""
SELECT period AS month, currency, count(*) AS refunds,
       sum(amount_minor) AS refunded_minor, max(at) AS last_refunded_at
  FROM movements m
 WHERE kind = 'refund' GROUP BY period, currency ORDER BY period DESC, currency
""")

_REFUNDS_BY_REASON_SQL = projection("""
SELECT reason, currency, count(*) AS refunds,
       sum(amount_minor) AS refunded_minor, max(at) AS last_refunded_at
  FROM movements m
 WHERE kind = 'refund' GROUP BY reason, currency ORDER BY refunded_minor DESC, reason
""")

_REFUNDS_BY_SITE_SQL = projection("""
SELECT c.code AS customer_code, s.code AS site_code, s.name AS site_name, count(*) AS refunds,
       sum(amount_minor) AS refunded_minor, max(at) AS last_refunded_at
  FROM movements m JOIN customers c ON c.id = m.customer_id JOIN sites s ON s.id = m.site_id
 WHERE kind = 'refund' GROUP BY s.id ORDER BY refunded_minor DESC, c.code, s.code
""")

_REFUNDS_BY_CUSTOMER_SQL = projection("""
SELECT c.code AS customer_code, m.currency, count(*) AS refunds,
       sum(amount_minor) AS refunded_minor, max(at) AS last_refunded_at
  FROM movements m JOIN customers c ON c.id = m.customer_id
 WHERE kind = 'refund' GROUP BY c.code, m.currency ORDER BY refunded_minor DESC, c.code
""")

_REFUND_REASONS_BY_MONTH_SQL = projection("""
SELECT reason, period AS month, count(*) AS refunds,
       sum(amount_minor) AS refunded_minor, max(at) AS last_refunded_at
  FROM movements m
 WHERE kind = 'refund' GROUP BY reason, period ORDER BY period DESC, refunded_minor DESC
""")
