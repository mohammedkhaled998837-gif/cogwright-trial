"""The cash, tax and refund reports: money moving, and money moving back.

A movement report answers a different question from a position report: not what is owed, but
what actually arrived, what went back and when. They live together because they read the same
two tables and share the rule that the month is the month the money moved.
"""

from __future__ import annotations

from datetime import timedelta

from cogwright.domain.report_cash_types import (
    CashCustomerRow,
    CashDay,
    CashMonth,
    CashSiteRow,
    CashTotals,
    CashWeek,
)
from cogwright.domain.reports_aging import AgingReports
from cogwright.domain.reports_base import ReportBase
from cogwright.domain.reports_money_helpers import period_label
from cogwright.domain.reports_refunds import RefundReports
from cogwright.domain.reports_tax import TaxReports
from cogwright.specs.clock import start_of_day, to_iso, zone_shift
from cogwright.specs.errors import ValidationError


class CashReports(TaxReports, AgingReports, RefundReports, ReportBase):
    """What moved in and out, by month, by quarter, by account and by reason."""

    def cash_by_month(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        months: int | None = None,
    ) -> list[CashMonth]:
        """Money in and money back out, month by month, newest first.

        A refund is printed beside the receipts rather than netted into them: a shop that
        took 500 and gave 120 back has two facts to report, and a single 380 hides the one
        that says a customer was unhappy.
        """
        start, end = self._window(since, until)
        if months is not None:
            if months < 1:
                raise ValidationError("the window must be at least one month", months=months)
            start = to_iso(self.clock.now() - timedelta(days=31 * months))
        return [
            CashMonth(
                month=str(row["month"]),
                receipts=int(row["receipts"]),
                received=self._money(row["received_minor"]),
                refunds=int(row["refunds"]),
                refunded=self._money(row["refunded_minor"]),
                net=self._money(row["net_minor"]),
            )
            for row in self._queries.cash_by_month(since=start, until=end)
        ]

    def cash_by_quarter(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        months: int | None = None,
    ) -> list[CashMonth]:
        """The same cash figures grouped into calendar quarters, newest first.

        A quarter is three of the month rows added up, so the two reports can never tell
        different stories about the same window: the months are the only place the figures
        are read from the book.
        """
        return self._roll_up_cash(
            self.cash_by_month(since=since, until=until, months=months), "quarter"
        )

    def cash_by_year(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        months: int | None = None,
    ) -> list[CashMonth]:
        """The same cash figures grouped into calendar years, newest first."""
        return self._roll_up_cash(
            self.cash_by_month(since=since, until=until, months=months), "year"
        )

    def _roll_up_cash(self, months: list[CashMonth], span: str) -> list[CashMonth]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[CashMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            CashMonth(
                month=period,
                receipts=sum(row.receipts for row in rows),
                received=self._money(sum(row.received.minor for row in rows)),
                refunds=sum(row.refunds for row in rows),
                refunded=self._money(sum(row.refunded.minor for row in rows)),
                net=self._money(sum(row.net.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def cash_by_week(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        months: int | None = None,
    ) -> list[CashWeek]:
        """Money in and out per week, newest first, with the week named by its Monday.

        The window is the same one the month report uses, so a month and its four or five
        weeks are read over the same days and can be compared without a second command.
        """
        start, end = self._window(since, until)
        if months is not None:
            if months < 1:
                raise ValidationError("the window must be at least one month", months=months)
            start = to_iso(self.clock.now() - timedelta(days=31 * months))
        return [
            CashWeek(
                week=str(row["week"]),
                receipts=int(row["receipts"]),
                received=self._money(row["received_minor"]),
                refunds=int(row["refunds"]),
                refunded=self._money(row["refunded_minor"]),
                net=self._money(row["net_minor"]),
            )
            for row in self._queries.cash_by_week(
                zone_shift(start_of_day(self.clock.today(), self.clock.zone)),
                since=start,
                until=end,
            )
        ]

    def cash_by_customer(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        months: int | None = None,
        by_week: bool = False,
    ) -> list[CashCustomerRow]:
        """The same cash, split by the account it came from, newest month or week first.

        A week is named by its Monday, the same rule the cash report uses, so a week read here
        and a week read there are the same seven days.
        """
        start, end = self._window(since, until)
        if months is not None:
            if months < 1:
                raise ValidationError("the window must be at least one month", months=months)
            start = to_iso(self.clock.now() - timedelta(days=31 * months))
        return [
            CashCustomerRow(
                month=str(row["month"]),
                customer_code=str(row["customer_code"]),
                receipts=int(row["receipts"]),
                received=self._money(row["received_minor"]),
                refunds=int(row["refunds"]),
                refunded=self._money(row["refunded_minor"]),
                net=self._money(row["net_minor"]),
            )
            for row in self._queries.cash_by_customer(
                since=start, until=end, span="week" if by_week else "month"
            )
        ]

    def cash_by_site(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        months: int | None = None,
        by_week: bool = False,
    ) -> list[CashSiteRow]:
        """The same cash, split by the site it was paid for, newest month or week first.

        A site's cash is the money paid on the jobs opened for it, which is the figure a
        manager needs before deciding which address is worth the drive.
        """
        start, end = self._window(since, until)
        if months is not None:
            if months < 1:
                raise ValidationError("the window must be at least one month", months=months)
            start = to_iso(self.clock.now() - timedelta(days=31 * months))
        return [
            CashSiteRow(
                month=str(row["month"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"] or ""),
                receipts=int(row["receipts"]),
                received=self._money(row["received_minor"]),
                refunds=int(row["refunds"]),
                refunded=self._money(row["refunded_minor"]),
                net=self._money(row["net_minor"]),
            )
            for row in self._queries.cash_by_site(
                since=start, until=end, span="week" if by_week else "month"
            )
        ]

    def cash_by_day(self, *, since: str | None = None, until: str | None = None) -> list[CashDay]:
        """The till, day by day, newest first."""
        start, end = self._window(since, until)
        return [
            CashDay(
                day=str(row["day"]),
                receipts=int(row["receipts"]),
                received=self._money(row["received_minor"]),
                refunds=int(row["refunds"]),
                refunded=self._money(row["refunded_minor"]),
                net=self._money(row["net_minor"]),
            )
            for row in self._queries.cash_by_day(
                zone_shift(start_of_day(self.clock.today(), self.clock.zone)),
                since=start,
                until=end,
            )
        ]

    def cash_totals(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        months: int | None = None,
    ) -> CashTotals:
        """The cash window in one line: what came in, what went back, and the net.

        The months are added up here rather than by the caller so the footer under the table
        and the table itself can never disagree about the same window.
        """
        rows = self.cash_by_month(since=since, until=until, months=months)
        return CashTotals(
            months=len(rows),
            receipts=sum(row.receipts for row in rows),
            received=self._money(sum(row.received.minor for row in rows)),
            refunds=sum(row.refunds for row in rows),
            refunded=self._money(sum(row.refunded.minor for row in rows)),
            net=self._money(sum(row.net.minor for row in rows)),
        )
