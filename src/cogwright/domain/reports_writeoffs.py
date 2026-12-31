"""The write-off side of the money book: what the shop decided not to collect."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from cogwright.domain.report_types import days_past, receivable_bucket
from cogwright.domain.report_writeoff_types import (
    WriteOffMonth,
    WriteOffNetRow,
    WriteOffReason,
    WriteOffSite,
    WrittenOffBucket,
    WrittenOffRow,
    WrittenOffTotal,
)
from cogwright.domain.reports_money_helpers import period_label
from cogwright.specs.clock import Clock, to_iso
from cogwright.specs.clock import from_iso as _parse_moment
from cogwright.specs.errors import ValidationError
from cogwright.specs.money import Money


class WriteOffReports:
    """The write-off reports, mixed into the money book."""

    clock: Clock
    _queries: Any
    currency: str
    _window: Callable[..., tuple[str | None, str | None]]
    _since: Callable[..., str]
    _money: Callable[[int | None], Money]

    def written_offs(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[WrittenOffRow]:
        """The money the shop has decided not to collect, bill by bill.

        It is a report of a decision, not of a balance: the amount given up is named
        separately from what is still owed, so a partial write-off is not mistaken for a
        closed account.
        """
        start, end = self._window(since, until)
        return [
            WrittenOffRow(
                number=str(row["number"]),
                customer_code=str(row["customer_code"]),
                written_off=self._money(row["written_off_minor"]),
                outstanding=self._money(row["outstanding_minor"]),
            )
            for row in self._queries.written_off_invoices(since=start, until=end)
        ]

    def written_off_by_site(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[WriteOffSite]:
        """What each site has had written off, the biggest decision first.

        The account report says who the shop gave up on; this says which address. A shop
        writing off one site twice is deciding about a site, not about a customer.
        """
        start, end = self._window(since, until)
        return [
            WriteOffSite(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                write_offs=int(row["write_offs"]),
                written_off=self._money(row["written_off_minor"]),
                last_written_off_at=str(row["last_written_off_at"]),
            )
            for row in self._queries.written_off_by_site(since=start, until=end)
        ]

    def written_off_totals(
        self, *, days: int | None = None, since: str | None = None, until: str | None = None
    ) -> list[WrittenOffTotal]:
        """What each account has had written off, over a window of days or all of it.

        The window is on the decision: a bill issued last year and given up on this month is
        this month's write-off, because that is when the shop decided.
        """
        if days is not None and days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        since, until = self._window(since, until)
        if days is not None:
            since = self._since(days)
        return [
            WrittenOffTotal(
                customer_code=str(row["customer_code"]),
                write_offs=int(row["write_offs"]),
                written_off=self._money(row["written_off_minor"]),
                last_written_off_at=str(row["last_written_off_at"]),
            )
            for row in self._queries.written_off_totals(since=since, until=until)
        ]

    def write_off_reasons(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[WriteOffReason]:
        """The money given up, grouped by the reason the shop gave it up for.

        Read by reason and not by month because the question this answers is which reason keeps
        coming back: a month tells an owner how bad it was, a reason tells them what to change.
        """
        start, end = self._window(since, until)
        return [
            WriteOffReason(
                reason=str(row["reason"]),
                write_offs=int(row["write_offs"]),
                written_off=self._money(int(row["written_off_minor"])),
            )
            for row in self._queries.write_offs_by_reason(since=start, until=end)
        ]

    def write_offs_by_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[WriteOffMonth]:
        """What the shop gave up on each month, newest first."""
        start, end = self._window(since, until)
        return [
            WriteOffMonth(
                month=str(row["month"]),
                write_offs=int(row["write_offs"]),
                written_off=self._money(row["written_off_minor"]),
            )
            for row in self._queries.write_offs_by_month(since=start, until=end)
        ]

    def write_offs_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[WriteOffMonth]:
        """What the shop gave up on, added up into calendar quarters, newest first.

        The quarters are the month rows summed in minor units, so the two views cannot
        disagree: a decision counted once in a month is counted once in its quarter.
        """
        return self._roll_up_write_offs(
            self.write_offs_by_month(since=since, until=until), "quarter"
        )

    def write_offs_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[WriteOffMonth]:
        """What the shop gave up on, added up into calendar years, newest first."""
        return self._roll_up_write_offs(self.write_offs_by_month(since=since, until=until), "year")

    def _roll_up_write_offs(
        self, months: list[WriteOffMonth], span: str = "quarter"
    ) -> list[WriteOffMonth]:
        """The write-off month rows added up into the period named by `span`, newest first."""
        grouped: dict[str, list[WriteOffMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            WriteOffMonth(
                month=period,
                write_offs=sum(row.write_offs for row in rows),
                written_off=self._money(sum(row.written_off.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def write_off_net(
        self,
        *,
        days: int | None = None,
        since: str | None = None,
        until: str | None = None,
    ) -> list[WriteOffNetRow]:
        """What each account was let off, beside what it paid back, over one window.

        Both sides are printed: a net figure on its own hides whether the money came back or
        never moved, and those are different facts about a customer.
        """
        if days is not None and days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        start, end = self._window(since, until)
        if days is not None:
            start = self._since(days)
        return [
            WriteOffNetRow(
                customer_code=str(row["customer_code"]),
                write_offs=int(row["write_offs"]),
                written_off=self._money(row["written_off_minor"]),
                recoveries=int(row["recoveries"]),
                recovered=self._money(row["recovered_minor"]),
            )
            for row in self._queries.write_off_net(since=start, until=end)
        ]

    def written_off_by_age(
        self,
        *,
        as_of: datetime | None = None,
        since: str | None = None,
        until: str | None = None,
    ) -> list[WrittenOffBucket]:
        """How much was given up on, by how late the bill was when the shop gave up.

        It answers the question the ageing report cannot: the money that aged past ninety days
        is not all still owed, and this is how much of it was written off instead.
        """
        limit = None if as_of is None else to_iso(as_of)
        start, end = self._window(since, until)
        totals: dict[str, tuple[int, int]] = {}
        for row in self._queries.written_off_invoices(since=start, until=end, moment=limit):
            decided = row["written_off_at"]
            due = row["due_at"]
            if decided is None:
                continue
            if limit is not None and str(decided) > limit:
                # A decision taken after the day being reported had not been taken yet.
                continue
            bucket = receivable_bucket(
                days_past(
                    None if due is None else str(due), _parse_moment(str(decided)), self.clock.zone
                )
            )
            write_offs, amount = totals.get(bucket, (0, 0))
            totals[bucket] = (write_offs + 1, amount + int(row["written_off_minor"]))
        return [
            WrittenOffBucket(
                bucket=bucket,
                write_offs=totals[bucket][0],
                written_off=self._money(totals[bucket][1]),
            )
            for bucket in ["current", "1-30", "31-60", "61-90", "90+"]
            if bucket in totals
        ]
