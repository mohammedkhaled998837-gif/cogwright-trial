"""Reporting queries: aggregates computed by the database, never row by row.

Every function here is one set-based statement. Nothing loads a table into Python to
add it up, which is what keeps a report usable on a database with years of history.
"""

from __future__ import annotations

from cogwright.store.database import Database
from cogwright.store.movements import movement_report, projection
from cogwright.store.reports_fleet import FleetQueries
from cogwright.store.reports_job_margin import JobMarginQueries
from cogwright.store.reports_margin import (
    LABOUR_AMOUNT,  # noqa: F401  (re-exported)
    MarginQueries,
)
from cogwright.store.reports_quality import QualityQueries
from cogwright.store.reports_receivables import ReceivableQueries
from cogwright.store.reports_stock import StockQueries
from cogwright.store.reports_stock_position import StockPositionQueries
from cogwright.store.reports_throughput import ThroughputQueries
from cogwright.store.reports_time import TimeQueries
from cogwright.store.reports_warranty import WarrantyQueries
from cogwright.store.statements import (
    statement,
)

_OPEN_QUOTATIONS_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS quotations,
       sum(q.total_minor) AS value_minor,
       min(coalesce(q.expires_at, '9999-12-31')) AS soonest_expires_at
  FROM quotations q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
 WHERE q.state IN ('draft', 'issued')
   AND (? IS NULL OR q.expires_at IS NULL OR q.expires_at <= ?)
 GROUP BY s.id
 ORDER BY value_minor DESC, c.code, s.code
"""

_OPEN_QUOTATIONS_BY_CUSTOMER_SQL = """
SELECT c.code AS customer_code,
       c.name AS customer_name,
       count(*) AS quotations,
       sum(q.total_minor) AS value_minor,
       min(coalesce(q.expires_at, '9999-12-31')) AS soonest_expires_at
  FROM quotations q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN customers c ON c.id = w.customer_id
 WHERE q.state IN ('draft', 'issued')
   AND (? IS NULL OR q.expires_at IS NULL OR q.expires_at <= ?)
 GROUP BY c.id
 ORDER BY value_minor DESC, c.code
"""

_OPEN_QUOTATIONS_SQL = """
SELECT w.number AS work_order, q.revision, q.state, c.code AS customer_code,
       q.total_minor, q.expires_at
  FROM quotations q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN customers c ON c.id = w.customer_id
 WHERE q.state IN ('draft', 'issued')
   AND (? IS NULL OR q.expires_at IS NULL OR q.expires_at <= ?)
 ORDER BY coalesce(q.expires_at, q.created_at), w.number
"""


class ReportQueries(
    ReceivableQueries,
    QualityQueries,
    FleetQueries,
    TimeQueries,
    ThroughputQueries,
    MarginQueries,
    WarrantyQueries,
    StockQueries,
    StockPositionQueries,
    JobMarginQueries,
):
    """Read-only aggregates over the shop's history."""

    def __init__(self, database: Database, zone: str = "UTC") -> None:
        self.zone = zone
        self._database = database

    quotations_by_month = movement_report(
        projection("""
        SELECT month, sum(priced) AS quotations, sum(total_minor) AS quoted_minor,
               sum(accepted) AS accepted, sum(won_minor) AS won_minor,
               sum(declined) AS declined
          FROM pricing GROUP BY month ORDER BY month DESC
    """)
    )

    open_quotations_by_site = statement(
        _OPEN_QUOTATIONS_BY_SITE_SQL,
        lambda horizon: (
            horizon,
            horizon,
        ),
        "Open quotations per site, with the soonest expiry on each site's list.",
    )

    open_quotations_by_customer = statement(
        _OPEN_QUOTATIONS_BY_CUSTOMER_SQL,
        lambda horizon: (
            horizon,
            horizon,
        ),
        "Open quotations per account, with the soonest expiry on each account's list.",
    )

    open_quotations = statement(
        _OPEN_QUOTATIONS_SQL,
        lambda horizon: (
            horizon,
            horizon,
        ),
        "Quotations still waiting on a decision, with the value at stake.",
    )
