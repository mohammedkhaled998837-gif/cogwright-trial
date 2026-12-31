"""Margin and revenue: what the work earned, by part, by class, by person and by place.

Every statement here is money against money, so the arithmetic fragment that rounds hours
at a rate comes from one constant rather than being respelled in each of them.
"""

from __future__ import annotations

from cogwright.store.database import Database
from cogwright.store.movements import movement_report, projection

#: Hours at a rate, rounded half up at the minor unit, in integer arithmetic.
LABOUR_AMOUNT = "(l.hours_hundredths * l.rate_minor + 50) / 100"


_PARTS_MARGIN_SQL = projection("""
SELECT p.sku,
       p.name,
       sum(l.quantity) AS quantity,
       sum(l.quantity * l.unit_price_minor) AS revenue_minor,
       sum(l.quantity * l.unit_cost_minor) AS cost_minor,
       sum(l.quantity * (l.unit_price_minor - l.unit_cost_minor)) AS margin_minor
  FROM fitted l
  JOIN parts p ON p.id = l.part_id
 GROUP BY p.id
 ORDER BY margin_minor DESC
""")
_PARTS_MARGIN_BY_SITE_SQL = projection("""
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(DISTINCT l.id) AS lines,
       sum(l.quantity) AS quantity,
       sum(l.quantity * l.unit_price_minor) AS revenue_minor,
       sum(l.quantity * l.unit_cost_minor) AS cost_minor,
       sum(l.quantity * (l.unit_price_minor - l.unit_cost_minor)) AS margin_minor
  FROM fitted l
  JOIN work_orders w ON w.id = l.work_order_id
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
 GROUP BY s.id
 ORDER BY margin_minor DESC, c.code, s.code
""")
_PARTS_MARGIN_BY_CUSTOMER_SQL = projection("""
SELECT c.code AS customer_code,
       c.name AS customer_name,
       count(DISTINCT l.id) AS lines,
       sum(l.quantity) AS quantity,
       sum(l.quantity * l.unit_price_minor) AS revenue_minor,
       sum(l.quantity * l.unit_cost_minor) AS cost_minor,
       sum(l.quantity * (l.unit_price_minor - l.unit_cost_minor)) AS margin_minor
  FROM fitted l
  JOIN work_orders w ON w.id = l.work_order_id
  JOIN customers c ON c.id = w.customer_id
 GROUP BY c.id
 ORDER BY margin_minor DESC, c.code
""")
_PARTS_MARGIN_BY_MONTH_SQL = projection("""
SELECT substr(l.day, 1, 7) AS month,
       count(DISTINCT l.id) AS lines,
       sum(l.quantity) AS quantity,
       sum(l.quantity * l.unit_price_minor) AS revenue_minor,
       sum(l.quantity * l.unit_cost_minor) AS cost_minor,
       sum(l.quantity * (l.unit_price_minor - l.unit_cost_minor)) AS margin_minor
  FROM fitted l
 GROUP BY month
 ORDER BY month DESC
""")
_MARGIN_BY_CLASS_SQL = projection("""
SELECT p.part_class,
       count(DISTINCT p.id) AS parts,
       sum(l.quantity) AS quantity,
       sum(l.quantity * l.unit_price_minor) AS revenue_minor,
       sum(l.quantity * l.unit_cost_minor) AS cost_minor,
       sum(l.quantity * (l.unit_price_minor - l.unit_cost_minor)) AS margin_minor
  FROM fitted l
  JOIN parts p ON p.id = l.part_id
 GROUP BY p.part_class
 ORDER BY margin_minor DESC, p.part_class
""")
_LABOUR_BY_TECHNICIAN_SQL = projection("""
SELECT l.technician AS technician,
       count(DISTINCT l.id) AS lines,
       sum(l.hours_hundredths) AS hours_hundredths,
       sum(l.value_minor) AS value_minor
  FROM labour l
 GROUP BY l.technician
 ORDER BY hours_hundredths DESC, l.technician
""")
_LABOUR_BY_RATE_CLASS_SQL = projection("""
SELECT l.rate_class AS rate_class,
       count(DISTINCT l.id) AS lines,
       sum(l.hours_hundredths) AS hours_hundredths,
       sum(l.value_minor) AS value_minor
  FROM labour l
 GROUP BY l.rate_class
 ORDER BY hours_hundredths DESC, l.rate_class
""")
_LABOUR_BY_SITE_SQL = projection("""
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(DISTINCT l.id) AS lines,
       sum(l.hours_hundredths) AS hours_hundredths,
       sum(l.value_minor) AS value_minor
  FROM labour l
  JOIN work_orders w ON w.id = l.work_order_id
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
 GROUP BY s.id
 ORDER BY hours_hundredths DESC, c.code, s.code
""")
_LABOUR_BY_MONTH_SQL = projection("""
SELECT substr(l.performed_on, 1, 7) AS month,
       count(DISTINCT l.id) AS lines,
       sum(l.hours_hundredths) AS hours_hundredths,
       sum(l.value_minor) AS value_minor
  FROM labour l
 GROUP BY month
 ORDER BY month DESC
""")
_LABOUR_BY_TECHNICIAN_MONTH_SQL = projection("""
SELECT l.technician AS technician,
       substr(l.performed_on, 1, 7) AS month,
       count(DISTINCT l.id) AS lines,
       sum(l.hours_hundredths) AS hours_hundredths,
       sum(l.value_minor) AS value_minor
  FROM labour l
 GROUP BY l.technician, month
 ORDER BY month DESC, hours_hundredths DESC, l.technician
""")
_REVENUE_BY_SITE_SQL = projection("""
SELECT c.code AS customer_code, s.code AS site_code, s.name AS site_name,
       sum(m.kind='invoice') AS invoices, sum(m.billed) AS invoiced_minor,
       sum(m.cash) AS paid_minor,
       (SELECT sum(b.outstanding_minor) FROM balances b WHERE b.site_id=s.id)
           AS outstanding_minor
  FROM movements m JOIN customers c ON c.id=m.customer_id JOIN sites s ON s.id=m.site_id
 WHERE NOT m.cancelled_same_day
 GROUP BY s.id ORDER BY invoiced_minor DESC, c.code, s.code
""")

_REVENUE_BY_CUSTOMER_SQL = projection("""
SELECT c.code AS customer_code, c.name AS customer_name,
       sum(m.kind='invoice') AS invoices, sum(m.billed) AS invoiced_minor,
       sum(m.cash) AS paid_minor,
       (SELECT sum(b.outstanding_minor) FROM balances b WHERE b.customer_id=c.id)
           AS outstanding_minor
  FROM movements m JOIN customers c ON c.id=m.customer_id
 WHERE NOT m.cancelled_same_day
 GROUP BY c.id ORDER BY invoiced_minor DESC, c.code
""")


class MarginQueries:
    """Read-only aggregates over what the shop charged and what it cost."""

    def __init__(self, database: Database) -> None:
        self._database = database

    """Read-only aggregates over what the shop charged and what it cost."""

    parts_margin = movement_report(_PARTS_MARGIN_SQL)
    parts_margin_by_site = movement_report(_PARTS_MARGIN_BY_SITE_SQL)
    parts_margin_by_customer = movement_report(_PARTS_MARGIN_BY_CUSTOMER_SQL)
    parts_margin_by_month = movement_report(_PARTS_MARGIN_BY_MONTH_SQL)
    margin_by_class = movement_report(_MARGIN_BY_CLASS_SQL)
    labour_by_technician = movement_report(_LABOUR_BY_TECHNICIAN_SQL)
    labour_by_rate_class = movement_report(_LABOUR_BY_RATE_CLASS_SQL)
    labour_by_site = movement_report(_LABOUR_BY_SITE_SQL)
    labour_by_month = movement_report(_LABOUR_BY_MONTH_SQL)
    labour_by_technician_month = movement_report(_LABOUR_BY_TECHNICIAN_MONTH_SQL)

    labour_revenue = movement_report(
        projection("""
        SELECT count(DISTINCT id) AS lines, sum(hours_hundredths) AS hours_hundredths,
               sum(value_minor) AS value_minor FROM booked
    """)
    )
    revenue_by_site = movement_report(_REVENUE_BY_SITE_SQL)
    revenue_by_customer = movement_report(_REVENUE_BY_CUSTOMER_SQL)
