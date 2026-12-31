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

# The open list as it stood at the end of the requested window. A later
# acceptance or replacement cannot reach back and remove an earlier offer.
_OPEN_QUOTES = """
, offers AS (
    SELECT q.*, CASE WHEN :until IS NULL THEN state ELSE 'issued' END AS offer_state
      FROM quotations q
     WHERE (:since IS NULL OR issued_at >= :since)
       AND ((:until IS NULL AND state IN ('draft','issued'))
        OR (issued_at < :until
            AND (accepted_at IS NULL OR accepted_at >= :until)
            AND (declined_at IS NULL OR declined_at >= :until)
            AND (superseded_at IS NULL OR superseded_at >= :until)
            AND (state <> 'expired' OR updated_at >= :until)))
       AND (:horizon IS NULL OR expires_at IS NULL OR expires_at <= :horizon)
)
"""

_OPEN_QUOTATIONS_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS quotations,
       sum(q.total_minor) AS value_minor,
       min(coalesce(q.expires_at, '9999-12-31')) AS soonest_expires_at
  FROM offers q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
 GROUP BY s.id
 ORDER BY value_minor DESC, c.code, s.code
"""

_OPEN_QUOTATIONS_BY_CUSTOMER_SQL = """
SELECT c.code AS customer_code,
       c.name AS customer_name,
       count(*) AS quotations,
       sum(q.total_minor) AS value_minor,
       min(coalesce(q.expires_at, '9999-12-31')) AS soonest_expires_at
  FROM offers q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN customers c ON c.id = w.customer_id
 GROUP BY c.id
 ORDER BY value_minor DESC, c.code
"""

_OPEN_QUOTATIONS_SQL = """
SELECT w.number AS work_order, q.revision, q.offer_state AS state, c.code AS customer_code,
       q.total_minor, q.expires_at
  FROM offers q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN customers c ON c.id = w.customer_id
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

    open_quotations_by_site = movement_report(
        projection(_OPEN_QUOTES + _OPEN_QUOTATIONS_BY_SITE_SQL)
    )
    open_quotations_by_customer = movement_report(
        projection(_OPEN_QUOTES + _OPEN_QUOTATIONS_BY_CUSTOMER_SQL)
    )
    open_quotations = movement_report(projection(_OPEN_QUOTES + _OPEN_QUOTATIONS_SQL))
