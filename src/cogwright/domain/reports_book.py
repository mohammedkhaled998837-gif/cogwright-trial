"""The book: whose money it is, by account, by site and by month.

The close adds up a period; the book says who the money belongs to. They read the same movements
but answer different questions, so the book reads live here and the close has its own module.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from cogwright.domain.report_types import (
    AccountMonth,
    AccountYear,
    CustomerScorecard,
    SiteWork,
)
from cogwright.domain.reports_money_helpers import period_label


class BookReads:
    """Who the money belongs to, and how each account is doing."""

    #: Supplied by the report object that composes this mixin.
    _queries: Any
    _money: Callable[..., Any]

    def customer_scorecards(self) -> list[CustomerScorecard]:
        """One line per account, the biggest spender first.

        The account report answers money and the job report answers work; this answers both
        about one account on one line, which is the view a manager has open while on the
        phone. Owed is the bill less what was paid, and open jobs are the ones not yet out of
        the shop.
        """
        return [
            CustomerScorecard(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                jobs=int(row["jobs"] or 0),
                open_jobs=int(row["open_jobs"] or 0),
                invoiced=self._money(row["invoiced_minor"]),
                owed=self._money(row["owed_minor"]),
                last_job_at=str(row["last_job_at"] or ""),
            )
            for row in self._queries.customer_scorecards()
        ]

    def accounts_by_month(self) -> list[AccountMonth]:
        """Accounts opened each month, newest first, with how many of them were billed at once.

        Growth is accounts opened; a business is accounts billed. Reading the two on one line
        is the point: a month that opened five accounts and billed none is a month of quotes.
        """
        return [
            AccountMonth(
                month=str(row["month"]),
                accounts=int(row["accounts"] or 0),
                billed=int(row["billed"] or 0),
            )
            for row in self._queries.accounts_by_month()
        ]

    def accounts_by_year(self) -> list[AccountYear]:
        """Accounts opened each year, and how many of them were billed in that year.

        The year is its months added up, never a second reading of the accounts, so the year
        and the months behind it cannot disagree.
        """
        grouped: dict[str, list[AccountMonth]] = {}
        for row in self.accounts_by_month():
            grouped.setdefault(period_label(row.month, "year"), []).append(row)
        return [
            AccountYear(
                period=period,
                accounts=sum(row.accounts for row in rows),
                billed=sum(row.billed for row in rows),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def work_by_site(self) -> list[SiteWork]:
        """The jobs and the money on each site, the biggest earner first.

        An account with three sites and one good one is a different conversation from an
        account with one site, and the account report cannot tell them apart. Open jobs are
        counted apart from the total because they are the reason somebody is still driving
        there.
        """
        return [
            SiteWork(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                jobs=int(row["jobs"] or 0),
                open_jobs=int(row["open_jobs"] or 0),
                invoiced=self._money(row["invoiced_minor"]),
            )
            for row in self._queries.work_by_site()
        ]
