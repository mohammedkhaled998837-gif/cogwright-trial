"""Margin and revenue: what the work earned, by part, by class, by person and by place.

Every statement here is money against money, so the arithmetic fragment that rounds hours
at a rate comes from one constant rather than being respelled in each of them.
"""

from __future__ import annotations

import sqlite3

from cogwright.store.database import Database
from cogwright.store.statements import statement, windowed

#: Hours at a rate, rounded half up at the minor unit, in integer arithmetic.
LABOUR_AMOUNT = "(l.hours_hundredths * l.rate_minor + 50) / 100"


_PARTS_MARGIN_SQL = """
SELECT p.sku,
       p.name,
       sum(l.quantity) AS quantity,
       sum(l.quantity * l.unit_price_minor) AS revenue_minor,
       sum(l.quantity * l.unit_cost_minor) AS cost_minor,
       sum(l.quantity * (l.unit_price_minor - l.unit_cost_minor)) AS margin_minor
  FROM work_order_parts l
  JOIN parts p ON p.id = l.part_id
 WHERE l.recorded_at >= ?
 GROUP BY p.id
 ORDER BY margin_minor DESC
"""
_PARTS_MARGIN_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS lines,
       sum(l.quantity) AS quantity,
       sum(l.quantity * l.unit_price_minor) AS revenue_minor,
       sum(l.quantity * l.unit_cost_minor) AS cost_minor,
       sum(l.quantity * (l.unit_price_minor - l.unit_cost_minor)) AS margin_minor
  FROM work_order_parts l
  JOIN work_orders w ON w.id = l.work_order_id
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
{where}
 GROUP BY s.id
 ORDER BY margin_minor DESC, c.code, s.code
"""
_PARTS_MARGIN_BY_CUSTOMER_SQL = """
SELECT c.code AS customer_code,
       c.name AS customer_name,
       count(*) AS lines,
       sum(l.quantity) AS quantity,
       sum(l.quantity * l.unit_price_minor) AS revenue_minor,
       sum(l.quantity * l.unit_cost_minor) AS cost_minor,
       sum(l.quantity * (l.unit_price_minor - l.unit_cost_minor)) AS margin_minor
  FROM work_order_parts l
  JOIN work_orders w ON w.id = l.work_order_id
  JOIN customers c ON c.id = w.customer_id
{where}
 GROUP BY c.id
 ORDER BY margin_minor DESC, c.code
"""
_PARTS_MARGIN_BY_MONTH_SQL = """
SELECT substr(l.recorded_at, 1, 7) AS month,
       count(*) AS lines,
       sum(l.quantity) AS quantity,
       sum(l.quantity * l.unit_price_minor) AS revenue_minor,
       sum(l.quantity * l.unit_cost_minor) AS cost_minor,
       sum(l.quantity * (l.unit_price_minor - l.unit_cost_minor)) AS margin_minor
  FROM work_order_parts l
{where}
 GROUP BY month
 ORDER BY month DESC
"""
_MARGIN_BY_CLASS_SQL = """
SELECT p.part_class,
       count(DISTINCT p.id) AS parts,
       sum(l.quantity) AS quantity,
       sum(l.quantity * l.unit_price_minor) AS revenue_minor,
       sum(l.quantity * l.unit_cost_minor) AS cost_minor,
       sum(l.quantity * (l.unit_price_minor - l.unit_cost_minor)) AS margin_minor
  FROM work_order_parts l
  JOIN parts p ON p.id = l.part_id
 WHERE l.recorded_at >= ?
 GROUP BY p.part_class
 ORDER BY margin_minor DESC, p.part_class
"""
_LABOUR_BY_TECHNICIAN_SQL = """
SELECT l.technician AS technician,
       count(*) AS lines,
       sum(l.hours_hundredths) AS hours_hundredths,
       sum((l.hours_hundredths * l.rate_minor + 50) / 100) AS value_minor
  FROM work_order_labour l
{where}
 GROUP BY l.technician
 ORDER BY hours_hundredths DESC, l.technician
"""
_LABOUR_BY_RATE_CLASS_SQL = """
SELECT l.rate_class AS rate_class,
       count(*) AS lines,
       sum(l.hours_hundredths) AS hours_hundredths,
       sum((l.hours_hundredths * l.rate_minor + 50) / 100) AS value_minor
  FROM work_order_labour l
{where}
 GROUP BY l.rate_class
 ORDER BY hours_hundredths DESC, l.rate_class
"""
_LABOUR_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS lines,
       sum(l.hours_hundredths) AS hours_hundredths,
       sum((l.hours_hundredths * l.rate_minor + 50) / 100) AS value_minor
  FROM work_order_labour l
  JOIN work_orders w ON w.id = l.work_order_id
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
{where}
 GROUP BY s.id
 ORDER BY hours_hundredths DESC, c.code, s.code
"""
_LABOUR_BY_MONTH_SQL = """
SELECT substr(l.performed_on, 1, 7) AS month,
       count(*) AS lines,
       sum(l.hours_hundredths) AS hours_hundredths,
       sum((l.hours_hundredths * l.rate_minor + 50) / 100) AS value_minor
  FROM work_order_labour l
{where}
 GROUP BY month
 ORDER BY month DESC
"""
_LABOUR_BY_TECHNICIAN_MONTH_SQL = """
SELECT l.technician AS technician,
       substr(l.performed_on, 1, 7) AS month,
       count(*) AS lines,
       sum(l.hours_hundredths) AS hours_hundredths,
       sum((l.hours_hundredths * l.rate_minor + 50) / 100) AS value_minor
  FROM work_order_labour l
{where}
 GROUP BY l.technician, month
 ORDER BY month DESC, hours_hundredths DESC, l.technician
"""
_REVENUE_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(i.id) AS invoices,
       sum(i.total_minor) AS invoiced_minor,
       sum(i.paid_minor) AS paid_minor,
       sum(b.outstanding_minor) AS outstanding_minor
  FROM invoices i
  JOIN invoice_balances b ON b.invoice_id = i.id
  JOIN customers c ON c.id = b.customer_id
  JOIN work_orders w ON w.id = i.work_order_id
  JOIN sites s ON s.id = w.site_id
 WHERE i.issued_at >= ?
   AND (? IS NULL OR i.issued_at < ?)
   AND i.state <> 'void'
 GROUP BY s.id
 ORDER BY invoiced_minor DESC, c.code, s.code
"""
_REVENUE_BY_CUSTOMER_SQL = """
SELECT c.code AS customer_code,
       c.name AS customer_name,
       count(i.id) AS invoices,
       sum(i.total_minor) AS invoiced_minor,
       sum(i.paid_minor) AS paid_minor,
       sum(b.outstanding_minor) AS outstanding_minor
  FROM invoices i
  JOIN invoice_balances b ON b.invoice_id = i.id
  JOIN customers c ON c.id = b.customer_id
 WHERE i.issued_at >= ?
   AND (? IS NULL OR i.issued_at < ?)
   AND i.state <> 'void'
 GROUP BY c.id
 ORDER BY invoiced_minor DESC
"""


class MarginQueries:
    """Read-only aggregates over what the shop charged and what it cost."""

    def __init__(self, database: Database) -> None:
        self._database = database

    """Read-only aggregates over what the shop charged and what it cost."""

    parts_margin = statement(
        _PARTS_MARGIN_SQL,
        lambda since: (since,),
        "Revenue, cost and margin on parts fitted since `since`, per part.",
    )
    parts_margin_by_site = windowed(
        _PARTS_MARGIN_BY_SITE_SQL,
        "l.recorded_at",
        lambda since=None, until=None: (since, until),
        "Parts fitted per site, with what they earned and what they cost.",
    )
    parts_margin_by_customer = windowed(
        _PARTS_MARGIN_BY_CUSTOMER_SQL,
        "l.recorded_at",
        lambda since=None, until=None: (since, until),
        "Parts fitted per account, with what they earned and what they cost.",
    )
    parts_margin_by_month = windowed(
        _PARTS_MARGIN_BY_MONTH_SQL,
        "l.recorded_at",
        lambda since=None, until=None: (since, until),
        "Parts fitted each month, with what they were charged at and what they cost.",
    )
    margin_by_class = statement(
        _MARGIN_BY_CLASS_SQL,
        lambda since: (since,),
        "Revenue, cost and margin on parts fitted since `since`, per part class.",
    )

    def labour_revenue(self, *, since: str) -> sqlite3.Row | None:
        """Hours recorded since `since`, at the rate captured on each line.

        This is what the shop's labour was worth in the window, whether or not the bill for
        it has gone out: the hours were worked either way, and a report that hid them until
        an invoice existed would hide the work in progress that matters most.
        """
        return self._database.query_one(
            """
            SELECT count(*) AS lines,
                   sum(l.hours_hundredths) AS hours_hundredths,
                   sum((l.hours_hundredths * l.rate_minor + 50) / 100) AS value_minor
              FROM work_order_labour l
             WHERE l.recorded_at >= ?
            """,
            (since,),
        )

    labour_by_technician = windowed(
        _LABOUR_BY_TECHNICIAN_SQL,
        "l.recorded_at",
        lambda since=None, until=None: (since, until),
        "Hours booked per technician in a window, at the rate captured on each line.",
    )
    labour_by_technician_month = windowed(
        _LABOUR_BY_TECHNICIAN_MONTH_SQL,
        "l.performed_on",
        lambda since=None, until=None: (since, until),
        "Hours booked per technician per month, so a name can be read across the year.",
    )
    labour_by_rate_class = windowed(
        _LABOUR_BY_RATE_CLASS_SQL,
        "l.recorded_at",
        lambda since=None, until=None: (since, until),
        "Hours booked per rate class in a window, at the rate captured on each line.",
    )
    labour_by_site = windowed(
        _LABOUR_BY_SITE_SQL,
        "l.recorded_at",
        lambda since=None, until=None: (since, until),
        "Hours booked per site in a window, at the rate captured on each line.",
    )
    labour_by_month = windowed(
        _LABOUR_BY_MONTH_SQL,
        "l.performed_on",
        lambda since=None, until=None: (since, until),
        "Hours booked each month, and what they were worth on the lines.",
    )
    revenue_by_site = statement(
        _REVENUE_BY_SITE_SQL,
        lambda since, until: (since, until, until),
        "Invoiced totals and outstanding balance per site, since `since`.",
    )
    revenue_by_customer = statement(
        _REVENUE_BY_CUSTOMER_SQL,
        lambda since, until: (since, until, until),
        "Invoiced totals and outstanding balance per customer, since `since`.",
    )
