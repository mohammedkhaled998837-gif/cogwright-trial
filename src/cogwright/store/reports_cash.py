"""Cash taken and returned in each local day, week or month."""

from __future__ import annotations

from cogwright.store.movements import movement_report, projection
from cogwright.store.reports_cash_account import CashByAccount
from cogwright.store.reports_refunds import (
    _REFUND_REASONS_BY_MONTH_SQL,
    _REFUNDS_BY_CUSTOMER_SQL,
    _REFUNDS_BY_MONTH_SQL,
    _REFUNDS_BY_REASON_SQL,
    _REFUNDS_BY_SITE_SQL,
    _REFUNDS_SQL,
)
from cogwright.store.reports_tax import TaxQueries

_CASH_BY_MONTH_SQL = projection("""
SELECT period AS month, currency,
       sum(kind = 'payment') AS receipts, sum(max(cash,0)) AS received_minor,
       sum(kind = 'refund') AS refunds, sum(max(-cash,0)) AS refunded_minor,
       sum(cash) AS net_minor
  FROM movements WHERE kind IN ('payment','refund')
 GROUP BY month, currency ORDER BY month DESC, currency
""")

_CASH_BY_WEEK_SQL = projection("""
SELECT date(day,'weekday 0','-6 days') AS week, currency,
       sum(kind = 'payment') AS receipts, sum(max(cash,0)) AS received_minor,
       sum(kind = 'refund') AS refunds, sum(max(-cash,0)) AS refunded_minor,
       sum(cash) AS net_minor
  FROM movements WHERE kind IN ('payment','refund')
 GROUP BY week, currency ORDER BY week DESC, currency
""")

_CASH_BY_DAY_SQL = projection("""
SELECT day AS day, currency,
       sum(kind = 'payment') AS receipts, sum(max(cash,0)) AS received_minor,
       sum(kind = 'refund') AS refunds, sum(max(-cash,0)) AS refunded_minor,
       sum(cash) AS net_minor
  FROM movements WHERE kind IN ('payment','refund')
 GROUP BY day, currency ORDER BY day DESC, currency
""")


class CashQueries(CashByAccount, TaxQueries):
    cash_by_month = movement_report(_CASH_BY_MONTH_SQL)
    cash_by_week = movement_report(_CASH_BY_WEEK_SQL)
    cash_by_day = movement_report(_CASH_BY_DAY_SQL)
    refunds = movement_report(_REFUNDS_SQL)
    refunds_by_month = movement_report(_REFUNDS_BY_MONTH_SQL)
    refunds_by_reason = movement_report(_REFUNDS_BY_REASON_SQL)
    refunds_by_site = movement_report(_REFUNDS_BY_SITE_SQL)
    refunds_by_customer = movement_report(_REFUNDS_BY_CUSTOMER_SQL)
    refund_reasons_by_month = movement_report(_REFUND_REASONS_BY_MONTH_SQL)


__all__ = ["CashQueries"]
