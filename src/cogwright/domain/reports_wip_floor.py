"""The work-in-progress side of the floor reports: what is open, and what came in."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from cogwright.domain.report_buckets import aging_bucket
from cogwright.domain.report_types_fleet import IntakeMonth, IntakePeriod
from cogwright.domain.report_types_work import (
    CustomerWip,
    IntakeCount,
    SiteIntake,
    SiteStates,
    SiteWip,
    TechnicianWip,
    WipRow,
)
from cogwright.domain.reports_money_helpers import period_label
from cogwright.specs.errors import ValidationError
from cogwright.specs.money import Money


class WipReports:
    """The open-work reports, mixed into the floor reports."""

    _queries: Any
    clock: Any
    _window: Callable[..., tuple[str | None, str | None]]
    currency: str
    _since: Callable[..., str]
    _money: Callable[[int | None], Money]

    def work_in_progress(self) -> list[WipRow]:
        now = self.clock.today().isoformat()
        return [
            WipRow(
                number=str(row["number"]),
                state=str(row["state"]),
                priority=str(row["priority"]),
                customer_code=str(row["customer_code"]),
                serial_number=str(row["serial_number"]),
                days_open=int(row["days_open"]),
                bucket=aging_bucket(int(row["days_open"])),
            )
            for row in self._queries.work_in_progress(now=now, zone=self.clock.zone)
        ]

    def wip_by_site(self) -> list[SiteWip]:
        """The open jobs added up per site, the site waiting longest first.

        The account board says whose work is stacking up; this says which address to send the
        fitter to. The bucket is the same ageing the job board uses, so the two read together.
        """
        now = self.clock.today().isoformat()
        return [
            SiteWip(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                jobs=int(row["jobs"]),
                oldest_days=int(row["oldest_days"] or 0),
                oldest_bucket=aging_bucket(int(row["oldest_days"] or 0)),
                waiting_on_parts=int(row["waiting_on_parts"] or 0),
            )
            for row in self._queries.wip_by_site(now=now, zone=self.clock.zone)
        ]

    def wip_by_customer(self) -> list[CustomerWip]:
        """The open jobs added up per account, the account waiting longest first.

        The board answers which job; this answers whose work is stacking up, which is the
        question that decides who gets a call and who gets a fitter.
        """
        now = self.clock.today().isoformat()
        return [
            CustomerWip(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                jobs=int(row["jobs"]),
                oldest_days=int(row["oldest_days"] or 0),
                oldest_bucket=aging_bucket(int(row["oldest_days"] or 0)),
                waiting_on_parts=int(row["waiting_on_parts"] or 0),
            )
            for row in self._queries.wip_by_customer(now=now, zone=self.clock.zone)
        ]

    def wip_by_technician(self) -> list[TechnicianWip]:
        """The open jobs added up per technician, the one holding the oldest job first.

        The site board says where to send a fitter; this says who is already carrying work, and
        the hours are what that person has booked against the jobs still open. A technician
        missing from the list is not idle - it is a technician whose work is all billed.
        """
        now = self.clock.today().isoformat()
        return [
            TechnicianWip(
                technician=str(row["technician"]),
                jobs=int(row["jobs"]),
                hours=round(int(row["hours_hundredths"] or 0) / 100, 2),
                oldest_days=int(row["oldest_days"] or 0),
                oldest_bucket=aging_bucket(int(row["oldest_days"] or 0)),
                waiting_on_parts=int(row["waiting_on_parts"] or 0),
            )
            for row in self._queries.wip_by_technician(now=now, zone=self.clock.zone)
        ]

    def intake_by_month(
        self,
        *,
        days: int | None = None,
        since: str | None = None,
        until: str | None = None,
    ) -> list[IntakeMonth]:
        """Jobs taken in each month, newest first, with the urgent ones counted apart.

        The single-window count answers "was this a busy week"; this answers "which months
        were busy, and which ones were bad", which is the question an owner asks when deciding
        whether to hire for the season or for the emergencies.
        """
        if days is not None and days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        start, end = self._window(since, until)
        if days is not None:
            start = self._since(days)
        return [
            IntakeMonth(
                month=str(row["month"]),
                jobs=int(row["jobs"] or 0),
                urgent=int(row["urgent"] or 0),
            )
            for row in self._queries.intake_by_month(since=start, until=end)
        ]

    def jobs_opened(self, *, days: int = 7) -> IntakeCount:
        """How many jobs were taken in over the window, and how many of them were urgent.

        The count answers "was this a busy week"; the urgent count answers "was it a bad one",
        and the two are read together.
        """
        if days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        row = self._queries.jobs_opened(since=self._since(days))
        if row is None:
            return IntakeCount(jobs=0, urgent=0)
        return IntakeCount(jobs=int(row["jobs"] or 0), urgent=int(row["urgent"] or 0))

    def intake_by_quarter(
        self, *, days: int | None = None, since: str | None = None, until: str | None = None
    ) -> list[IntakePeriod]:
        """Jobs taken in added up into calendar quarters, newest first.

        A quarter is its months added up, so the quarter and the months behind it cannot
        disagree about how much work came through the door.
        """
        return self._roll_up_intake(
            self.intake_by_month(days=days, since=since, until=until), "quarter"
        )

    def intake_by_year(
        self, *, days: int | None = None, since: str | None = None, until: str | None = None
    ) -> list[IntakePeriod]:
        """Jobs taken in added up into calendar years, newest first."""
        return self._roll_up_intake(
            self.intake_by_month(days=days, since=since, until=until), "year"
        )

    def _roll_up_intake(self, months: list[IntakeMonth], span: str) -> list[IntakePeriod]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[IntakeMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            IntakePeriod(
                period=period,
                jobs=sum(row.jobs for row in rows),
                urgent=sum(row.urgent for row in rows),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def intake_by_site(
        self, *, days: int | None = None, since: str | None = None, until: str | None = None
    ) -> list[SiteIntake]:
        """Jobs taken in at each site, the busiest first, with the urgent ones counted apart.

        The month view says when the shop was busy; this says where the work came from, which
        is what decides where the next fitter goes.
        """
        if days is not None and days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        start, end = self._window(since, until)
        if days is not None:
            start = self._since(days)
        return [
            SiteIntake(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                jobs=int(row["jobs"] or 0),
                urgent=int(row["urgent"] or 0),
            )
            for row in self._queries.intake_by_site(since=start, until=end)
        ]

    def state_counts_by_site(self) -> list[SiteStates]:
        """How many jobs sit in each state per site, the sites in code order.

        The flat count says the floor is busy; this says which address the work is at, which
        is the difference between sending a fitter and ringing a site.
        """
        places: dict[tuple[str, str], dict[str, Any]] = {}
        for row in self._queries.state_counts_by_site():
            key = (str(row["customer_code"]), str(row["site_code"]))
            entry = places.setdefault(key, {"site_name": str(row["site_name"]), "states": {}})
            entry["states"][str(row["state"])] = int(row["total"])
        return [
            SiteStates(
                customer_code=code,
                site_code=site,
                site_name=str(entry["site_name"]),
                states=dict(entry["states"]),
            )
            for (code, site), entry in places.items()
        ]

    def state_counts_by_priority(self) -> dict[str, dict[str, int]]:
        """The state counts, split by priority: `{"in_progress": {"normal": 7, ...}}`.

        The order is the state order the flat report uses, so the two can be read side by
        side, and a state with no job at a priority simply has no key for it.
        """
        counts: dict[str, dict[str, int]] = {}
        for row in self._queries.state_counts_by_priority():
            counts.setdefault(str(row["state"]), {})[str(row["priority"])] = int(row["total"])
        return counts

    def state_counts(self) -> dict[str, int]:
        return {str(row["state"]): int(row["total"]) for row in self._queries.state_counts()}
