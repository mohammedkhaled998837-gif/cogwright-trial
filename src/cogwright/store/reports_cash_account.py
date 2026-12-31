"""Cash by account or site, grouped by the day the money moved."""

from __future__ import annotations

import sqlite3

from cogwright.store.movements import movements, projection
from cogwright.store.reports_money import MoneyQueries

CASH_SPANS: dict[str, str] = {
    "month": "substr({column}, 1, 7)",
    "week": "date({column}, 'weekday 0', '-6 days')",
}

_CASH = projection("""
SELECT {period} AS month, c.code AS customer_code, c.name AS customer_name,
       s.code AS site_code, s.name AS site_name, m.currency,
       sum(kind = 'payment') AS receipts, sum(max(cash,0)) AS received_minor,
       sum(kind = 'refund') AS refunds, sum(max(-cash,0)) AS refunded_minor,
       sum(cash) AS net_minor
  FROM movements m JOIN customers c ON c.id = m.customer_id
  JOIN sites s ON s.id = m.site_id
 WHERE kind IN ('payment','refund')
 GROUP BY month, c.id, CASE WHEN :view = 'site' THEN s.id END, m.currency
 ORDER BY month DESC, received_minor DESC, c.code, s.code
""")


class CashByAccount(MoneyQueries):
    def _cash(
        self, view: str, span: str, since: str | None, until: str | None
    ) -> list[sqlite3.Row]:
        if span not in CASH_SPANS:
            raise ValueError(f"unknown span {span!r}")
        sql = _CASH.format(period=CASH_SPANS[span].format(column="day"))
        return movements(self._database, sql, zone=self.zone, since=since, until=until, view=view)

    def cash_by_site(
        self, *, since: str | None = None, until: str | None = None, span: str = "month"
    ) -> list[sqlite3.Row]:
        return self._cash("site", span, since, until)

    def cash_by_customer(
        self, *, since: str | None = None, until: str | None = None, span: str = "month"
    ) -> list[sqlite3.Row]:
        return self._cash("customer", span, since, until)
