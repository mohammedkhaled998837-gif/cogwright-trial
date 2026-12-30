"""Reporting queries: aggregates computed by the database, never row by row.

Every function here is one set-based statement. Nothing loads a table into Python to
add it up, which is what keeps a report usable on a database with years of history.
"""

from __future__ import annotations

import sqlite3

from cogwright.store.database import Database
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

    def __init__(self, database: Database) -> None:
        self._database = database

    #: A released job, with the instant the shop let it go. The audit trail is the only place
    #: the release is recorded with a time, so both grouped reports read it from there rather
    #: than guessing from the state column.

    def quotations_by_month(self, *, since: str | None, until: str | None) -> list[sqlite3.Row]:
        """Quotations raised each month, and how many of them were taken up.

        Grouped by the month the quotation was raised, not the month it was decided: the
        question this answers is how much work the shop priced that month, and how much of it
        came back. Superseded revisions are left out, because a re-priced quotation is one
        decision the shop made, not two.
        """
        clauses = ["q.state != 'superseded'"]
        params: list[str] = []
        if since is not None:
            clauses.append("q.created_at >= ?")
            params.append(since)
        if until is not None:
            clauses.append("q.created_at < ?")
            params.append(until)
        where = " WHERE " + " AND ".join(clauses)
        return self._database.query(
            f"""
            SELECT substr(q.created_at, 1, 7) AS month,
                   count(*) AS quotations,
                   sum(q.total_minor) AS quoted_minor,
                   sum(CASE WHEN q.state = 'accepted' THEN 1 ELSE 0 END) AS accepted,
                   sum(CASE WHEN q.state = 'accepted' THEN q.total_minor ELSE 0 END) AS won_minor,
                   sum(CASE WHEN q.state = 'declined' THEN 1 ELSE 0 END) AS declined
              FROM quotations q
            {where}
             GROUP BY month
             ORDER BY month DESC
            """,
            tuple(params),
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
