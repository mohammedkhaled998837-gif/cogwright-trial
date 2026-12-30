"""The chasing side of the money book: notices sent, and the credit behind them."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from cogwright.domain.report_money_types_chase import (
    ChaseCustomer,
    ChaseMonth,
    ChasePeriod,
    ChaseSite,
    CreditBand,
    CreditPosition,
)
from cogwright.domain.reports_money_helpers import period_label
from cogwright.specs.money import Money


class ChaseReports:
    """The chasing and credit reports, mixed into the money book."""

    _queries: Any
    currency: str
    _window: Callable[..., tuple[str | None, str | None]]
    _money: Callable[[int | None], Money]

    def collections_by_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[ChaseMonth]:
        """How much chasing the shop did each month, newest first."""
        start, end = self._window(since, until)
        return [
            ChaseMonth(
                month=str(row["month"]),
                notices=int(row["notices"]),
                invoices=int(row["invoices"]),
                chased=self._money(row["chased_minor"]),
            )
            for row in self._queries.collections_by_month(since=start, until=end)
        ]

    def chases_by_customer(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[ChaseCustomer]:
        """The chasing effort per account, the most-chased account first.

        Read beside the month report, this says whether a busy month of chasing was one
        stubborn debt or a dozen small ones - which is the difference between a phone call and
        a policy.
        """
        start, end = self._window(since, until)
        return [
            ChaseCustomer(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                notices=int(row["notices"]),
                invoices=int(row["invoices"]),
                chased=self._money(row["chased_minor"]),
                last_chased_at=str(row["last_chased_at"]),
            )
            for row in self._queries.chases_by_customer(since=start, until=end)
        ]

    def chases_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[ChasePeriod]:
        """The chasing added up into calendar quarters, newest first.

        A quarter is its months added up, so the quarter and the months behind it cannot
        disagree about how much chasing the shop did. The bill count is summed, not counted
        again: the same bill chased in two months of the quarter is one bill.
        """
        grouped: dict[str, list[ChaseMonth]] = {}
        for row in self.collections_by_month(since=since, until=until):
            grouped.setdefault(period_label(row.month, "quarter"), []).append(row)
        return [
            ChasePeriod(
                period=period,
                notices=sum(row.notices for row in rows),
                invoices=sum(row.invoices for row in rows),
                chased=self._money(sum(row.chased.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def chases_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[ChasePeriod]:
        """The chasing added up into calendar years, newest first.

        The year is the months added up, so the annual figure and the monthly ones behind it
        always agree; the bill count is summed for the same reason a quarter sums it.
        """
        grouped: dict[str, list[ChaseMonth]] = {}
        for row in self.collections_by_month(since=since, until=until):
            grouped.setdefault(period_label(row.month, "year"), []).append(row)
        return [
            ChasePeriod(
                period=period,
                notices=sum(row.notices for row in rows),
                invoices=sum(row.invoices for row in rows),
                chased=self._money(sum(row.chased.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def chases_by_site(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[ChaseSite]:
        """The chasing effort per site, the most-chased site first.

        Read beside the per-account view, this says whether a stubborn debt is one address or
        the whole account, which is the difference between ringing a site manager and
        reviewing a customer.
        """
        start, end = self._window(since, until)
        return [
            ChaseSite(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                notices=int(row["notices"]),
                invoices=int(row["invoices"]),
                chased=self._money(row["chased_minor"]),
                last_chased_at=str(row["last_chased_at"]),
            )
            for row in self._queries.chases_by_site(since=start, until=end)
        ]

    def credit_positions(self, *, over_only: bool = False) -> list[CreditPosition]:
        """Every account with a credit limit, tightest headroom first.

        The list is read to answer one question - who is close to their limit - so the
        account with the least room comes first, and an account already past its limit is
        flagged rather than left to be worked out from two numbers.
        """
        positions = [
            CreditPosition(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                limit=self._money(row["credit_limit_minor"]),
                open_balance=self._money(row["open_minor"]),
                open_invoices=int(row["open_invoices"]),
            )
            for row in self._queries.credit_positions()
        ]
        return (
            [position for position in positions if position.over_limit] if over_only else positions
        )

    def credit_bands(self, *, over_only: bool = False) -> list[CreditBand]:
        """The accounts with a limit, added up by how much of it they have used.

        The band order is the order a manager reads them in, worst first: over the limit,
        at it, over half, under half, and nothing open. The limits and the balances are the
        same figures the position report prints, so the bands add up to it.
        """
        bands: dict[str, list[CreditPosition]] = {}
        for position in self.credit_positions(over_only=over_only):
            bands.setdefault(credit_band(position), []).append(position)
        return [
            CreditBand(
                band=name,
                accounts=len(rows),
                limit=self._money(sum(row.limit.minor for row in rows)),
                open_balance=self._money(sum(row.open_balance.minor for row in rows)),
                headroom=self._money(sum(row.headroom.minor for row in rows)),
            )
            for name, rows in sorted(bands.items(), key=lambda item: CREDIT_BAND_ORDER[item[0]])
        ]


CREDIT_BAND_ORDER: dict[str, int] = {
    "over limit": 0,
    "at limit": 1,
    "over half": 2,
    "under half": 3,
    "clear": 4,
}


def credit_band(position: CreditPosition) -> str:
    """Which stretch of its limit an account sits in.

    The bands are exclusive at the bottom and inclusive at the top, so an account exactly at
    its limit is "at limit" and not "over half", and every account lands in exactly one band.
    """
    if position.over_limit:
        return "over limit"
    if position.open_balance.minor == position.limit.minor:
        return "at limit"
    if position.open_balance.minor == 0:
        return "clear"
    if position.used_share > 50:
        return "over half"
    return "under half"
