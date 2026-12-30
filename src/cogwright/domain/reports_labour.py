"""The labour reports: the hours booked, what they earned and who booked them.

Labour is read apart from the shelf because the two answer different questions: hours are a
movement over a window, a stock figure is a position today. The grouping is the same idea
either way - by month, by quarter, by site, by person - so they are written once here.
"""

from __future__ import annotations

from cogwright.domain.report_types import (
    LabourMonth,
    LabourPeriod,
    LabourSummary,
    RateClassHours,
    SiteLabour,
    TechnicianHours,
    TechnicianMonth,
)
from cogwright.domain.reports_base import ReportBase
from cogwright.domain.reports_money_helpers import period_label
from cogwright.specs.errors import ValidationError


class LabourReports(ReportBase):
    """What the hours earned, grouped every way an owner asks for them."""

    def labour_revenue(self, *, days: int = 30) -> LabourSummary:
        """Hours booked in the window and what they were worth at the rates on the lines.

        Not "revenue" in the billed sense: a job that has been worked and not yet invoiced
        counts here, because the hours were spent.
        """
        row = self._queries.labour_revenue(since=self._since(days))
        if row is None:
            return LabourSummary(lines=0, hours=0.0, value=self._money(0))
        hundredths = int(row["hours_hundredths"] or 0)
        return LabourSummary(
            lines=int(row["lines"] or 0),
            hours=round(hundredths / 100, 2),
            value=self._money(row["value_minor"]),
        )

    def labour_by_technician(
        self, *, days: int | None = None, since: str | None = None, until: str | None = None
    ) -> list[TechnicianHours]:
        """Booked hours per technician, the busiest first.

        The hours are what the shop actually recorded against work, which is the closest thing
        it has to a utilisation figure: a technician with no hours booked this month is either
        on holiday or not being given work, and the report cannot tell which - only that
        somebody should ask.
        """
        if days is not None and days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        start, end = self._window(since, until)
        if days is not None:
            start = self._since(days)
        return [
            TechnicianHours(
                technician=str(row["technician"]),
                lines=int(row["lines"] or 0),
                hours=round(int(row["hours_hundredths"] or 0) / 100, 2),
                value=self._money(row["value_minor"]),
            )
            for row in self._queries.labour_by_technician(since=start, until=end)
        ]

    def labour_by_technician_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[TechnicianMonth]:
        """Each technician's hours broken down by the month they were worked.

        The shop-wide month figure says the hours fell; this says whose. Read a name down the
        column and a technician who stopped being given work shows as a run of empty months,
        which no single total can show.
        """
        start, end = self._window(since, until)
        return [
            TechnicianMonth(
                technician=str(row["technician"]),
                month=str(row["month"]),
                lines=int(row["lines"] or 0),
                hours=round(int(row["hours_hundredths"] or 0) / 100, 2),
                value=self._money(row["value_minor"]),
            )
            for row in self._queries.labour_by_technician_month(since=start, until=end)
        ]

    def labour_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[LabourPeriod]:
        """Booked hours added up into calendar quarters, newest first.

        A quarter is its months added up, so the quarter and the months behind it cannot
        disagree. Hours are rounded once, at the end, rather than per month.
        """
        grouped: dict[str, list[LabourMonth]] = {}
        for row in self.labour_by_month(since=since, until=until):
            grouped.setdefault(period_label(row.month, "quarter"), []).append(row)
        return [
            LabourPeriod(
                period=period,
                lines=sum(row.lines for row in rows),
                hours=round(sum(row.hours for row in rows), 2),
                value=self._money(sum(row.value.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def labour_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[LabourPeriod]:
        """Booked hours added up into calendar years, newest first.

        A year is its months added up, the same way a quarter is, so the three views cannot
        disagree about how many hours the shop booked.
        """
        grouped: dict[str, list[LabourMonth]] = {}
        for row in self.labour_by_month(since=since, until=until):
            grouped.setdefault(period_label(row.month, "year"), []).append(row)
        return [
            LabourPeriod(
                period=period,
                lines=sum(row.lines for row in rows),
                hours=round(sum(row.hours for row in rows), 2),
                value=self._money(sum(row.value.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def labour_by_rate_class(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RateClassHours]:
        """Booked hours split by the rate class they were charged at, the heaviest first.

        The technician view says who worked; this says what kind of work it was. A shop whose
        hours are mostly diagnostic is selling looking, not fixing, and the rate card is where
        that is either paid for or lost.
        """
        start, end = self._window(since, until)
        return [
            RateClassHours(
                rate_class=str(row["rate_class"]),
                lines=int(row["lines"] or 0),
                hours=round(int(row["hours_hundredths"] or 0) / 100, 2),
                value=self._money(row["value_minor"]),
            )
            for row in self._queries.labour_by_rate_class(since=start, until=end)
        ]

    def labour_by_site(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[SiteLabour]:
        """Booked hours per site, the busiest address first.

        Read beside the per-technician view, this says whether a quiet month was the people
        or the places: an address with no hours is a site nobody drove to.
        """
        start, end = self._window(since, until)
        return [
            SiteLabour(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                lines=int(row["lines"] or 0),
                hours=round(int(row["hours_hundredths"] or 0) / 100, 2),
                value=self._money(row["value_minor"]),
            )
            for row in self._queries.labour_by_site(since=start, until=end)
        ]

    def labour_by_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[LabourMonth]:
        """Booked hours month by month, newest first, grouped by the month they were worked."""
        start, end = self._window(since, until)
        return [
            LabourMonth(
                month=str(row["month"]),
                lines=int(row["lines"] or 0),
                hours=round(int(row["hours_hundredths"] or 0) / 100, 2),
                value=self._money(row["value_minor"]),
            )
            for row in self._queries.labour_by_month(since=start, until=end)
        ]
