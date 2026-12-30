"""The refund queries: what was paid back, by month, by site, by account and by reason."""

from __future__ import annotations

_REFUNDS_SQL = """
SELECT r.refunded_at, r.currency, r.amount_minor, r.reason, r.actor,
       i.number AS invoice_number, c.code AS customer_code
  FROM invoice_refunds r
  JOIN invoices i ON i.id = r.invoice_id
  JOIN work_orders w ON w.id = i.work_order_id
  JOIN customers c ON c.id = w.customer_id
 WHERE (? IS NULL OR r.refunded_at >= ?)
   AND (? IS NULL OR r.refunded_at < ?)
 ORDER BY r.refunded_at DESC, r.id DESC
"""


_REFUNDS_BY_MONTH_SQL = """
SELECT substr(f.refunded_at, 1, 7) AS month,
       f.currency,
       count(*) AS refunds,
       sum(f.amount_minor) AS refunded_minor
  FROM invoice_refunds f
 WHERE (? IS NULL OR f.refunded_at >= ?)
   AND (? IS NULL OR f.refunded_at < ?)
 GROUP BY month, f.currency
 ORDER BY month DESC, f.currency
"""


_REFUNDS_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS refunds,
       sum(r.amount_minor) AS refunded_minor,
       max(r.refunded_at) AS last_refunded_at
  FROM invoice_refunds r
  JOIN invoices i ON i.id = r.invoice_id
  JOIN work_orders w ON w.id = i.work_order_id
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
 WHERE (? IS NULL OR r.refunded_at >= ?)
   AND (? IS NULL OR r.refunded_at < ?)
 GROUP BY s.id
 ORDER BY sum(r.amount_minor) DESC, c.code, s.code
"""


_REFUNDS_BY_CUSTOMER_SQL = """
SELECT c.code AS customer_code, r.currency,
       count(*) AS refunds,
       sum(r.amount_minor) AS refunded_minor,
       max(r.refunded_at) AS last_refunded_at
  FROM invoice_refunds r
  JOIN invoices i ON i.id = r.invoice_id
  JOIN work_orders w ON w.id = i.work_order_id
  JOIN customers c ON c.id = w.customer_id
 WHERE (? IS NULL OR r.refunded_at >= ?)
   AND (? IS NULL OR r.refunded_at < ?)
 GROUP BY c.code, r.currency
 ORDER BY sum(r.amount_minor) DESC, c.code
"""


_REFUNDS_BY_REASON_SQL = """
SELECT r.reason, r.currency,
       count(*) AS refunds,
       sum(r.amount_minor) AS refunded_minor,
       max(r.refunded_at) AS last_refunded_at
  FROM invoice_refunds r
 WHERE (? IS NULL OR r.refunded_at >= ?)
   AND (? IS NULL OR r.refunded_at < ?)
 GROUP BY r.reason, r.currency
 ORDER BY sum(r.amount_minor) DESC, r.reason
"""


_REFUND_REASONS_BY_MONTH_SQL = """
SELECT f.reason AS reason,
       substr(f.refunded_at, 1, 7) AS month,
       count(*) AS refunds,
       sum(f.amount_minor) AS refunded_minor
  FROM invoice_refunds f
 WHERE (? IS NULL OR f.refunded_at >= ?)
   AND (? IS NULL OR f.refunded_at < ?)
 GROUP BY f.reason, month
 ORDER BY month DESC, refunded_minor DESC
"""
