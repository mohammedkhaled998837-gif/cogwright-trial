"""The refund side of the cash book: what was paid back, and why."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from cogwright.domain.report_money_types_close import (
    RefundCustomerTotal,
    RefundMonth,
    RefundReasonQuarter,
    RefundReasonTotal,
    RefundRow,
    RefundSiteTotal,
)
from cogwright.domain.reports_money_helpers import period_label
from cogwright.specs.money import Money


class RefundReports:
    """The refund reports, mixed into the cash book."""

    _queries: Any
    currency: str
    _window: Callable[..., tuple[str | None, str | None]]
    _since: Callable[..., str]
    _money: Callable[[int | None], Money]

    def refunds_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RefundMonth]:
        """Money given back, added up into calendar quarters, newest first.

        The quarters are the month rows summed, so the two views cannot disagree: a shop
        reading a quarter to a board is reading the same figures it reads month to month.
        """
        return self._roll_up_refunds(self.refunds_by_month(since=since, until=until), "quarter")

    def refunds_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RefundMonth]:
        """Money given back, added up into calendar years, newest first.

        The year is the months summed, the same way a quarter is, so a shop comparing this
        year with the last one reads two figures it can trust.
        """
        return self._roll_up_refunds(self.refunds_by_month(since=since, until=until), "year")

    def _roll_up_refunds(self, months: list[RefundMonth], span: str) -> list[RefundMonth]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[RefundMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            RefundMonth(
                month=period,
                refunds=sum(row.refunds for row in rows),
                refunded=self._money(sum(row.refunded.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def refunds(self, *, since: str | None = None, until: str | None = None) -> list[RefundRow]:
        """Every refund in the window, newest first, with the reason written on it."""
        start, end = self._window(since, until)
        return [
            RefundRow(
                when=str(row["refunded_at"]),
                invoice_number=str(row["invoice_number"]),
                customer_code=str(row["customer_code"]),
                amount=self._money(row["amount_minor"]),
                reason=str(row["reason"]),
                actor=str(row["actor"]),
            )
            for row in self._queries.refunds(since=start, until=end)
        ]

    def refunds_by_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RefundMonth]:
        """Money given back each month, newest first."""
        start, end = self._window(since, until)
        return [
            RefundMonth(
                month=str(row["month"]),
                refunds=int(row["refunds"]),
                refunded=self._money(row["refunded_minor"]),
            )
            for row in self._queries.refunds_by_month(since=start, until=end)
        ]

    def refunds_by_site(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RefundSiteTotal]:
        """What each site was given back, biggest first.

        The account view answers who was refunded; this answers which address, which is the
        one that decides whether the work or the customer is the problem.
        """
        start, end = self._window(since, until)
        return [
            RefundSiteTotal(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                refunds=int(row["refunds"]),
                refunded=self._money(row["refunded_minor"]),
                last_refunded_at=str(row["last_refunded_at"]),
            )
            for row in self._queries.refunds_by_site(since=start, until=end)
        ]

    def refunds_by_customer(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RefundCustomerTotal]:
        """What each account was given back, biggest first."""
        start, end = self._window(since, until)
        return [
            RefundCustomerTotal(
                customer_code=str(row["customer_code"]),
                refunds=int(row["refunds"]),
                refunded=self._money(row["refunded_minor"]),
                last_refunded_at=str(row["last_refunded_at"]),
            )
            for row in self._queries.refunds_by_customer(since=start, until=end)
        ]

    def refund_reasons_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RefundReasonQuarter]:
        """What each reason for refunding cost in each quarter, newest quarter first.

        The same month rows the reason report reads, added up three at a time, so the quarter
        and the month can never disagree about a reason: a shop paying for the same mistake
        every month sees it in one row per quarter.
        """
        start, end = self._window(since, until)
        grouped: dict[tuple[str, str], list[RefundReasonQuarter]] = {}
        for row in self._queries.refund_reasons_by_month(since=start, until=end):
            key = (str(row["reason"]), period_label(str(row["month"]), "quarter"))
            grouped.setdefault(key, []).append(
                RefundReasonQuarter(
                    reason=key[0],
                    quarter=key[1],
                    refunds=int(row["refunds"]),
                    refunded=self._money(row["refunded_minor"]),
                )
            )
        built = [
            RefundReasonQuarter(
                reason=reason,
                quarter=quarter,
                refunds=sum(row.refunds for row in rows),
                refunded=self._money(sum(row.refunded.minor for row in rows)),
            )
            for (reason, quarter), rows in grouped.items()
        ]
        return sorted(built, key=lambda row: (row.quarter, row.refunded.minor), reverse=True)

    def refunds_by_reason(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RefundReasonTotal]:
        """What each reason for refunding has cost, biggest first."""
        start, end = self._window(since, until)
        return [
            RefundReasonTotal(
                reason=str(row["reason"]),
                refunds=int(row["refunds"]),
                refunded=self._money(row["refunded_minor"]),
                last_refunded_at=str(row["last_refunded_at"]),
            )
            for row in self._queries.refunds_by_reason(since=start, until=end)
        ]
