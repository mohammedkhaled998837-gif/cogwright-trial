"""The movement queries: cash, tax and refunds, straight from the two money tables.

Kept apart from the position queries because a movement is counted by when the money moved and
a position is a balance as it stands: the two read the same tables with different windows, and
mixing them in one file is how a report ends up counting a payment twice.
"""

from __future__ import annotations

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
from cogwright.store.statements import statement

_CASH_BY_MONTH_SQL = """
WITH taken AS (
    SELECT substr(p.paid_at, 1, 7) AS month,
           p.currency,
           count(*) AS receipts,
           sum(p.amount_minor) AS received_minor
      FROM invoice_payments p
     WHERE (? IS NULL OR p.paid_at >= ?)
       AND (? IS NULL OR p.paid_at < ?)
     GROUP BY month, p.currency
), returned AS (
    SELECT substr(f.refunded_at, 1, 7) AS month,
           f.currency,
           count(*) AS refunds,
           sum(f.amount_minor) AS refunded_minor
      FROM invoice_refunds f
     WHERE (? IS NULL OR f.refunded_at >= ?)
       AND (? IS NULL OR f.refunded_at < ?)
     GROUP BY month, f.currency
), months AS (
    SELECT month, currency FROM taken
    UNION
    SELECT month, currency FROM returned
)
SELECT m.month,
       m.currency,
       coalesce(t.receipts, 0) AS receipts,
       coalesce(t.received_minor, 0) AS received_minor,
       coalesce(r.refunds, 0) AS refunds,
       coalesce(r.refunded_minor, 0) AS refunded_minor,
       coalesce(t.received_minor, 0) - coalesce(r.refunded_minor, 0) AS net_minor
  FROM months m
  LEFT JOIN taken t ON t.month = m.month AND t.currency = m.currency
  LEFT JOIN returned r ON r.month = m.month AND r.currency = m.currency
 ORDER BY m.month DESC, m.currency
"""

_CASH_BY_DAY_SQL = """
WITH taken AS (
    SELECT date(p.paid_at, ?) AS day,
           p.currency,
           count(*) AS receipts,
           sum(p.amount_minor) AS received_minor
      FROM invoice_payments p
     WHERE (? IS NULL OR p.paid_at >= ?)
       AND (? IS NULL OR p.paid_at < ?)
     GROUP BY day, p.currency
), returned AS (
    SELECT date(f.refunded_at, ?) AS day,
           f.currency,
           count(*) AS refunds,
           sum(f.amount_minor) AS refunded_minor
      FROM invoice_refunds f
     WHERE (? IS NULL OR f.refunded_at >= ?)
       AND (? IS NULL OR f.refunded_at < ?)
     GROUP BY day, f.currency
), days AS (
    SELECT day, currency FROM taken
    UNION
    SELECT day, currency FROM returned
)
SELECT d.day,
       d.currency,
       coalesce(t.receipts, 0) AS receipts,
       coalesce(t.received_minor, 0) AS received_minor,
       coalesce(r.refunds, 0) AS refunds,
       coalesce(r.refunded_minor, 0) AS refunded_minor,
       coalesce(t.received_minor, 0) - coalesce(r.refunded_minor, 0) AS net_minor
  FROM days d
  LEFT JOIN taken t ON t.day = d.day AND t.currency = d.currency
  LEFT JOIN returned r ON r.day = d.day AND r.currency = d.currency
 ORDER BY d.day DESC, d.currency
"""

_CASH_BY_WEEK_SQL = """
WITH taken AS (
    SELECT date(p.paid_at, ?, 'weekday 0', '-6 days') AS week,
           p.currency,
           count(*) AS receipts,
           sum(p.amount_minor) AS received_minor
      FROM invoice_payments p
     WHERE (? IS NULL OR p.paid_at >= ?)
       AND (? IS NULL OR p.paid_at < ?)
     GROUP BY week, p.currency
), returned AS (
    SELECT date(f.refunded_at, ?, 'weekday 0', '-6 days') AS week,
           f.currency,
           count(*) AS refunds,
           sum(f.amount_minor) AS refunded_minor
      FROM invoice_refunds f
     WHERE (? IS NULL OR f.refunded_at >= ?)
       AND (? IS NULL OR f.refunded_at < ?)
     GROUP BY week, f.currency
), weeks AS (
    SELECT week, currency FROM taken
    UNION
    SELECT week, currency FROM returned
)
SELECT w.week,
       w.currency,
       coalesce(t.receipts, 0) AS receipts,
       coalesce(t.received_minor, 0) AS received_minor,
       coalesce(r.refunds, 0) AS refunds,
       coalesce(r.refunded_minor, 0) AS refunded_minor,
       coalesce(t.received_minor, 0) - coalesce(r.refunded_minor, 0) AS net_minor
  FROM weeks w
  LEFT JOIN taken t ON t.week = w.week AND t.currency = w.currency
  LEFT JOIN returned r ON r.week = w.week AND r.currency = w.currency
 ORDER BY w.week DESC, w.currency
"""


class CashQueries(CashByAccount, TaxQueries):
    """Read-only aggregates over money that moved."""

    cash_by_month = statement(
        _CASH_BY_MONTH_SQL,
        lambda since, until: (since, since, until, until, since, since, until, until),
        "Money in and money back out per calendar month.",
    )

    cash_by_day = statement(
        _CASH_BY_DAY_SQL,
        lambda shift, since, until: (
            shift,
            since,
            since,
            until,
            until,
            shift,
            since,
            since,
            until,
            until,
        ),
        "Money in and out per calendar day, newest first, in the shop's days.",
    )

    cash_by_week = statement(
        _CASH_BY_WEEK_SQL,
        lambda shift, since, until: (
            shift,
            since,
            since,
            until,
            until,
            shift,
            since,
            since,
            until,
            until,
        ),
        "Money in and out per week in the shop's calendar, newest first.",
    )

    refunds = statement(
        _REFUNDS_SQL,
        lambda since, until: (since, since, until, until),
        "Every refund the shop gave, newest first, with the reason it gave it.",
    )

    refunds_by_month = statement(
        _REFUNDS_BY_MONTH_SQL,
        lambda since, until: (since, since, until, until),
        "Money given back each month, by the month it went back.",
    )

    refunds_by_site = statement(
        _REFUNDS_BY_SITE_SQL,
        lambda since, until: (since, since, until, until),
        "What each site was given back, biggest first, with how often.",
    )

    refunds_by_customer = statement(
        _REFUNDS_BY_CUSTOMER_SQL,
        lambda since, until: (since, since, until, until),
        "What each account was given back, biggest first, with how often.",
    )

    refunds_by_reason = statement(
        _REFUNDS_BY_REASON_SQL,
        lambda since, until: (since, since, until, until),
        "The same money grouped by the reason the shop wrote down.",
    )

    refund_reasons_by_month = statement(
        _REFUND_REASONS_BY_MONTH_SQL,
        lambda since, until: (since, since, until, until),
        "Refunds per reason and per month, so the reasons can be read a quarter at a time.",
    )


__all__ = ["CashQueries"]
