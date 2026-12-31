"""The book reports: what the shop is owed, how old it is, and what came back.

The revenue reports answer what the shop earned; these answer what it is still owed and how long
the debt has stood. They are read against a balance rather than a window, so they take an as-of
date and no span at all.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from cogwright.domain.report_money_types import (
    BookMonth,
    BookPeriod,
    BookRow,
    BookSummary,
    RecoveryBucket,
)
from cogwright.domain.report_types import (
    AgingBoardRow,
    ReceivableRow,
    days_past,
    receivable_bucket,
)
from cogwright.domain.reports_base import ReportBase
from cogwright.domain.reports_money_helpers import period_label
from cogwright.specs.calendar import cap_window, report_cutoff_before
from cogwright.specs.clock import from_iso as _parse_moment
from cogwright.specs.clock import to_iso
from cogwright.specs.errors import ValidationError


class BookReports(ReportBase):
    """What the book holds, and every decision that moved money out of it."""

    #: Supplied by the sibling mixins the composed report is built from.
    write_offs_by_month: Callable[..., list[Any]]
    recoveries_by_month: Callable[..., list[Any]]
    write_off_net: Callable[..., list[Any]]
    written_off_by_age: Callable[..., list[Any]]

    def book_by_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[BookMonth]:
        """The money book month by month, newest first.

        The write-offs and the recoveries are read from their own month reports and joined on
        the month, so a month that appears in one and not the other still prints: a month of
        recoveries with nothing written off is a real month and worth a row.
        """
        start, end = self._window(since, until)
        months: dict[str, BookMonth] = {}
        for row in self.write_offs_by_month(since=start, until=end):
            months[row.month] = BookMonth(
                month=row.month,
                write_offs=row.write_offs,
                written_off=row.written_off,
                recoveries=0,
                recovered=self._money(0),
            )
        for recovery in self.recoveries_by_month(since=start, until=end):
            current = months.get(recovery.month)
            months[recovery.month] = BookMonth(
                month=recovery.month,
                write_offs=0 if current is None else current.write_offs,
                written_off=self._money(0 if current is None else current.written_off.minor),
                recoveries=recovery.recoveries,
                recovered=recovery.recovered,
            )
        return [months[month] for month in sorted(months, reverse=True)]

    def book_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[BookPeriod]:
        """The money book added up into calendar quarters, newest first.

        A quarter is its months added up, never a second reading of the book, so the quarter
        and the months behind it cannot disagree. A quarter where the money only came back
        still prints: it is a quarter the shop got something back in.
        """
        return self._roll_up_book(self.book_by_month(since=since, until=until), "quarter")

    def book_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[BookPeriod]:
        """The money book added up into calendar years, newest first."""
        return self._roll_up_book(self.book_by_month(since=since, until=until), "year")

    def _roll_up_book(self, months: list[BookMonth], span: str) -> list[BookPeriod]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[BookMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            BookPeriod(
                period=period,
                write_offs=sum(row.write_offs for row in rows),
                written_off=self._money(sum(row.written_off.minor for row in rows)),
                recoveries=sum(row.recoveries for row in rows),
                recovered=self._money(sum(row.recovered.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def book(
        self,
        *,
        days: int | None = None,
        since: str | None = None,
        until: str | None = None,
        as_of: datetime | None = None,
    ) -> BookSummary:
        """One screen of the money book: owed now, given up and recovered in a window.

        The three figures answer different questions and are kept apart on purpose. Owed is a
        position today; written off and recovered are movements over a period. Adding them into
        one number would be a figure nobody can act on.
        """
        until = cap_window(until, as_of, self.clock.zone)
        cutoff = report_cutoff_before(until, self.clock.zone)
        board = self.aging_board(as_of=cutoff if cutoff is not None else as_of)
        net = self.write_off_net(days=days, since=since, until=until)
        return BookSummary(
            currency=self.currency,
            outstanding=self._money(sum(row.outstanding.minor for row in board)),
            invoices=sum(row.invoices for row in board),
            written_off=self._money(sum(row.written_off.minor for row in net)),
            write_offs=sum(row.write_offs for row in net),
            recovered=self._money(sum(row.recovered.minor for row in net)),
            recoveries=sum(row.recoveries for row in net),
        )

    def book_by_customer(
        self,
        *,
        days: int | None = None,
        since: str | None = None,
        until: str | None = None,
    ) -> list[BookRow]:
        """The money book account by account: owed today, given up and recovered in a window."""
        if days is not None and days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        start, end = self._window(since, until)
        if days is not None:
            start = self._since(days)
        return [
            BookRow(
                customer_code=str(row["customer_code"]),
                invoices=int(row["invoices"]),
                outstanding=self._money(row["outstanding_minor"]),
                write_offs=int(row["write_offs"]),
                written_off=self._money(row["written_off_minor"]),
                recoveries=int(row["recoveries"]),
                recovered=self._money(row["recovered_minor"]),
            )
            for row in self._queries.book_by_customer(since=start, until=end)
        ]

    def aging_board(self, *, as_of: datetime | None = None) -> list[AgingBoardRow]:
        """The ageing board: what each bucket still owes, and what was given up on.

        The two figures answer one question - what happened to the money that aged - and a
        manager reading only the owed column would think the ninety-day bucket was all
        collectable. Buckets with neither money owed nor money written off are left out.
        """
        owed = {row.bucket: row for row in self.receivables(as_of=as_of)}
        given_up = {row.bucket: row for row in self.written_off_by_age(as_of=as_of)}
        back = {row.bucket: row for row in self.recovered_by_age(as_of=as_of)}
        board: list[AgingBoardRow] = []
        for bucket in ["current", "1-30", "31-60", "61-90", "90+"]:
            owing = owed.get(bucket)
            written = given_up.get(bucket)
            recovered = back.get(bucket)
            if owing is None and written is None and recovered is None:
                continue
            board.append(
                AgingBoardRow(
                    bucket=bucket,
                    invoices=0 if owing is None else owing.invoices,
                    outstanding=self._money(0 if owing is None else owing.outstanding.minor),
                    write_offs=0 if written is None else written.write_offs,
                    written_off=self._money(0 if written is None else written.written_off.minor),
                    recoveries=0 if recovered is None else recovered.recoveries,
                    recovered=self._money(0 if recovered is None else recovered.recovered.minor),
                )
            )
        return board

    def receivables(self, *, as_of: datetime | None = None) -> list[ReceivableRow]:
        """What is owed, bucketed by how far past its due date it is.

        `as_of` ages the bills against a past day instead of now, which is what an operator
        reconciling last month's board needs.
        """
        moment = self.clock.now() if as_of is None else as_of
        totals: dict[str, tuple[int, int]] = {}
        rows = (
            self._queries.unpaid_invoices()
            if as_of is None
            else self._queries.unpaid_invoices_as_of(moment=to_iso(moment))
        )
        for row in rows:
            owed_minor = int(row["due_minor"] if as_of is None else row["outstanding_minor"])
            if owed_minor <= 0:
                continue
            due = row["due_at"]
            bucket = receivable_bucket(
                days_past(None if due is None else str(due), moment, self.clock.zone)
            )
            invoices, owed = totals.get(bucket, (0, 0))
            totals[bucket] = (invoices + 1, owed + owed_minor)
        order = ["current", "1-30", "31-60", "61-90", "90+"]
        return [
            ReceivableRow(
                bucket=bucket,
                invoices=totals[bucket][0],
                outstanding=self._money(totals[bucket][1]),
            )
            for bucket in order
            if bucket in totals
        ]

    def recovered_by_age(
        self, *, as_of: datetime | None = None, since: str | None = None, until: str | None = None
    ) -> list[RecoveryBucket]:
        """Money that came back, by how late the bill was when the money arrived.

        It is the third column of the same story: what is owed, what was given up on, and what
        came back anyway. A shop reads them together to judge whether chasing a debt pays.
        """
        limit = None if as_of is None else to_iso(as_of)
        totals: dict[str, tuple[int, int]] = {}
        start, end = self._window(since, until)
        for row in self._queries.recoveries_with_due_dates(since=start, until=end, moment=limit):
            recovered_at = str(row["recovered_at"])
            if limit is not None and recovered_at > limit:
                continue
            due = row["due_at"]
            moment = _parse_moment(recovered_at)
            bucket = receivable_bucket(
                days_past(None if due is None else str(due), moment, self.clock.zone)
            )
            recoveries, amount = totals.get(bucket, (0, 0))
            totals[bucket] = (recoveries + 1, amount + int(row["amount_minor"]))
        return [
            RecoveryBucket(
                bucket=bucket,
                recoveries=totals[bucket][0],
                recovered=self._money(totals[bucket][1]),
            )
            for bucket in ["current", "1-30", "31-60", "61-90", "90+"]
            if bucket in totals
        ]


__all__ = ["BookReports"]
