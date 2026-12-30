"""The per-account cash reads: money taken per site and per customer.

These two are here and not with the plain cash statements because they build their SQL at call
time from CASH_SPANS: the span is a choice the report makes, and the expressions are written here
so no caller can put its own SQL into the query.
"""

from __future__ import annotations

import sqlite3

from cogwright.store.reports_money import MoneyQueries

#: The two spans a per-account cash report can be read over. The expressions are written here
#: rather than passed in, so no caller can put its own SQL into the query.
CASH_SPANS: dict[str, str] = {
    "month": "substr({column}, 1, 7)",
    "week": "date({column}, 'weekday 0', '-6 days')",
}


class CashByAccount(MoneyQueries):
    """Money taken per site and per account, over a month or a week."""

    def cash_by_site(
        self, *, since: str | None = None, until: str | None = None, span: str = "month"
    ) -> list[sqlite3.Row]:
        """Money taken per site per month or week, with what was given back on that site.

        The site is the one on the job the money was for, so the sites add up to the account
        figures the same span prints. A refund is shown against the site it was given back on,
        which is the site whose work it was paid for.
        """
        if span not in CASH_SPANS:
            raise ValueError(f"unknown span {span!r}")
        paid = CASH_SPANS[span].format(column="p.paid_at")
        refunded = CASH_SPANS[span].format(column="f.refunded_at")
        return self._database.query(
            f"""
            WITH taken AS (
                SELECT {paid} AS month,
                       c.code AS customer_code,
                       s.code AS site_code,
                       s.name AS site_name,
                       p.currency,
                       count(*) AS receipts,
                       sum(p.amount_minor) AS received_minor
                  FROM invoice_payments p
                  JOIN invoices i ON i.id = p.invoice_id
                  JOIN work_orders w ON w.id = i.work_order_id
                  JOIN customers c ON c.id = w.customer_id
                  JOIN sites s ON s.id = w.site_id
                 WHERE (? IS NULL OR p.paid_at >= ?)
                   AND (? IS NULL OR p.paid_at < ?)
                 GROUP BY month, s.id, p.currency
            ), returned AS (
                SELECT {refunded} AS month,
                       s.code AS site_code,
                       f.currency,
                       count(*) AS refunds,
                       sum(f.amount_minor) AS refunded_minor
                  FROM invoice_refunds f
                  JOIN invoices i ON i.id = f.invoice_id
                  JOIN work_orders w ON w.id = i.work_order_id
                  JOIN sites s ON s.id = w.site_id
                 WHERE (? IS NULL OR f.refunded_at >= ?)
                   AND (? IS NULL OR f.refunded_at < ?)
                 GROUP BY month, s.id, f.currency
            ), keys AS (
                SELECT month, customer_code, site_code, site_name, currency FROM taken
                UNION
                SELECT month, NULL, site_code, NULL, currency FROM returned
            )
            SELECT k.month,
                   k.customer_code,
                   k.site_code,
                   k.site_name,
                   coalesce(t.receipts, 0) AS receipts,
                   coalesce(t.received_minor, 0) AS received_minor,
                   coalesce(r.refunds, 0) AS refunds,
                   coalesce(r.refunded_minor, 0) AS refunded_minor,
                   coalesce(t.received_minor, 0) - coalesce(r.refunded_minor, 0) AS net_minor
              FROM keys k
              LEFT JOIN taken t
                ON t.month = k.month AND t.site_code = k.site_code
               AND t.currency = k.currency
              LEFT JOIN returned r
                ON r.month = k.month AND r.site_code = k.site_code
               AND r.currency = k.currency
             ORDER BY k.month DESC, k.site_code
            """,  # noqa: S608 - the only interpolated text is CASH_SPANS above
            (since, since, until, until, since, since, until, until),
        )

    def cash_by_customer(
        self, *, since: str | None = None, until: str | None = None, span: str = "month"
    ) -> list[sqlite3.Row]:
        """Money taken per account per month or week, with what came back to that account.

        The span is when the money moved. A refund is shown on the account it was given back
        to, which is the only account the shop can name for it.
        """
        if span not in CASH_SPANS:
            raise ValueError(f"unknown span {span!r}")
        paid = CASH_SPANS[span].format(column="p.paid_at")
        refunded = CASH_SPANS[span].format(column="f.refunded_at")
        return self._database.query(
            f"""
            WITH taken AS (
                SELECT {paid} AS month,
                       c.code AS customer_code,
                       p.currency,
                       count(*) AS receipts,
                       sum(p.amount_minor) AS received_minor
                  FROM invoice_payments p
                  JOIN invoices i ON i.id = p.invoice_id
                  JOIN work_orders w ON w.id = i.work_order_id
                  JOIN customers c ON c.id = w.customer_id
                 WHERE (? IS NULL OR p.paid_at >= ?)
                   AND (? IS NULL OR p.paid_at < ?)
                 GROUP BY month, c.code, p.currency
            ), returned AS (
                SELECT {refunded} AS month,
                       c.code AS customer_code,
                       f.currency,
                       count(*) AS refunds,
                       sum(f.amount_minor) AS refunded_minor
                  FROM invoice_refunds f
                  JOIN invoices i ON i.id = f.invoice_id
                  JOIN work_orders w ON w.id = i.work_order_id
                  JOIN customers c ON c.id = w.customer_id
                 WHERE (? IS NULL OR f.refunded_at >= ?)
                   AND (? IS NULL OR f.refunded_at < ?)
                 GROUP BY month, c.code, f.currency
            ), keys AS (
                SELECT month, customer_code, currency FROM taken
                UNION
                SELECT month, customer_code, currency FROM returned
            )
            SELECT k.month,
                   k.customer_code,
                   coalesce(t.receipts, 0) AS receipts,
                   coalesce(t.received_minor, 0) AS received_minor,
                   coalesce(r.refunds, 0) AS refunds,
                   coalesce(r.refunded_minor, 0) AS refunded_minor,
                   coalesce(t.received_minor, 0) - coalesce(r.refunded_minor, 0) AS net_minor
              FROM keys k
              LEFT JOIN taken t
                ON t.month = k.month AND t.customer_code = k.customer_code
               AND t.currency = k.currency
              LEFT JOIN returned r
                ON r.month = k.month AND r.customer_code = k.customer_code
               AND r.currency = k.currency
             ORDER BY k.month DESC, k.customer_code
            """,  # noqa: S608 - the only interpolated text is CASH_SPANS above
            (since, since, until, until, since, since, until, until),
        )
