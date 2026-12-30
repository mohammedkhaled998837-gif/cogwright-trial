"""The floor: what is open, where it came from, how long it took and what is due."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from cogwright.domain.report_types import (
    CollectionDays,
    CollectionMonth,
    CustomerCollection,
    CustomerTurnaround,
    MaintenanceRow,
    ModelMaintenance,
    SiteMaintenance,
    SiteTurnaround,
    StateCycle,
    TechnicianTurnaround,
    TurnaroundMonth,
    TurnaroundPeriod,
    TurnaroundReport,
)
from cogwright.domain.reports_fleet_floor import FleetReports
from cogwright.domain.reports_money_helpers import period_label
from cogwright.domain.reports_wip_floor import WipReports
from cogwright.specs.errors import ValidationError
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money


class FloorReports(WipReports, FleetReports):
    """The floor: what is open, where it came from, how long it took and what is due."""

    #: Supplied by the report service this is mixed into.
    _queries: Any
    currency: str
    clock: Any
    _since: Callable[..., str]
    _money: Callable[[int | None], Money]
    _window: Callable[..., tuple[Any, Any]]

    def turnaround(self, *, days: int = 90) -> TurnaroundReport:
        row = self._queries.turnaround(since=self._since(days))
        if row is None or int(row["jobs"] or 0) == 0:
            return TurnaroundReport(jobs=0, average_days=0.0, worst_days=0.0)
        return TurnaroundReport(
            jobs=int(row["jobs"]),
            average_days=round(float(row["average_days"] or 0), 2),
            worst_days=round(float(row["worst_days"] or 0), 2),
        )

    def collection_days(self, *, days: int = 365) -> CollectionDays:
        """How long the shop waits to be paid, over the invoices issued in the window."""
        row = self._queries.collection_days(since=self._since(days))
        if row is None or int(row["paid_invoices"] or 0) == 0:
            return CollectionDays(paid_invoices=0, average_days=0.0, worst_days=0.0)
        return CollectionDays(
            paid_invoices=int(row["paid_invoices"]),
            average_days=round(float(row["average_days"] or 0), 2),
            worst_days=round(float(row["worst_days"] or 0), 2),
        )

    def collection_days_by_month(self, *, days: int = 365) -> list[CollectionMonth]:
        """How long the shop waited to be paid, month by month, newest first.

        The shop average says whether the money is slow; this says whether it is getting
        slower, which is the difference between a bad customer and a bad year.
        """
        return [
            CollectionMonth(
                month=str(row["month"]),
                paid_invoices=int(row["paid_invoices"]),
                average_days=round(float(row["average_days"] or 0), 2),
                worst_days=round(float(row["worst_days"] or 0), 2),
            )
            for row in self._queries.collection_days_by_month(since=self._since(days))
        ]

    def collection_days_by_quarter(self, *, days: int = 365) -> list[CollectionMonth]:
        """How long the shop waited to be paid, added up into calendar quarters.

        The average is weighted by the bills behind each month, not averaged from the months:
        a month with one bill must not weigh as much as a month with thirty. The worst day is
        the worst of the quarter, because one ninety-day wait is not diluted by a good month.
        """
        return self._roll_up_collection(self.collection_days_by_month(days=days), "quarter")

    def collection_days_by_year(self, *, days: int = 3650) -> list[CollectionMonth]:
        """How long the shop waited to be paid, added up into calendar years."""
        return self._roll_up_collection(self.collection_days_by_month(days=days), "year")

    def _roll_up_collection(
        self, months: list[CollectionMonth], span: str
    ) -> list[CollectionMonth]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[CollectionMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        rolled: list[CollectionMonth] = []
        for period, rows in sorted(grouped.items(), reverse=True):
            bills = sum(row.paid_invoices for row in rows)
            weighted = sum(row.average_days * row.paid_invoices for row in rows)
            rolled.append(
                CollectionMonth(
                    month=period,
                    paid_invoices=bills,
                    average_days=round(weighted / bills, 2) if bills else 0.0,
                    worst_days=max(row.worst_days for row in rows),
                )
            )
        return rolled

    def collection_days_by_customer(
        self, *, days: int = 365, min_invoices: int = 1
    ) -> list[CustomerCollection]:
        """How long each account takes to pay, the slowest first."""
        return [
            CustomerCollection(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                paid_invoices=int(row["paid_invoices"]),
                average_days=round(float(row["average_days"] or 0), 2),
                worst_days=round(float(row["worst_days"] or 0), 2),
            )
            for row in self._queries.collection_days_by_customer(since=self._since(days))
            if int(row["paid_invoices"]) >= max(min_invoices, 1)
        ]

    def cycle_by_state(self, *, min_visits: int = 1) -> list[StateCycle]:
        """Days a job spends in each state, the state that holds work longest first."""
        return [
            StateCycle(
                state=str(row["state"]),
                visits=int(row["visits"]),
                average_days=round(float(row["average_days"] or 0), 2),
                worst_days=round(float(row["worst_days"] or 0), 2),
            )
            for row in self._queries.cycle_by_state()
            if int(row["visits"]) >= max(min_visits, 1)
        ]

    def turnaround_by_customer(self, *, days: int = 90) -> list[CustomerTurnaround]:
        """How long each account's jobs sat on the floor, slowest account first.

        Read beside the shop-wide average, this is the report that names the account the
        delay belongs to instead of blaming the whole workshop for it.
        """
        return [
            CustomerTurnaround(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                jobs=int(row["jobs"]),
                average_days=round(float(row["average_days"] or 0), 2),
                worst_days=round(float(row["worst_days"] or 0), 2),
            )
            for row in self._queries.turnaround_by_customer(since=self._since(days))
        ]

    def turnaround_by_quarter(self, *, days: int = 90) -> list[TurnaroundPeriod]:
        """The turnaround added up into calendar quarters, newest first.

        A quarter's average is its released jobs divided by their wait, not the average of the
        monthly averages: a quiet month must not weigh as much as a busy one in the figure a
        manager is judged on.
        """
        return self._roll_up_turnaround(self.turnaround_by_month(days=days), "quarter")

    def turnaround_by_year(self, *, days: int = 3650) -> list[TurnaroundPeriod]:
        """The turnaround added up into calendar years, newest first.

        The same weighting the quarter view uses: the year's average is its jobs divided by
        their wait, never the average of the monthly averages.
        """
        return self._roll_up_turnaround(self.turnaround_by_month(days=days), "year")

    def _roll_up_turnaround(
        self, months: list[TurnaroundMonth], span: str
    ) -> list[TurnaroundPeriod]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[TurnaroundMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            TurnaroundPeriod(
                period=period,
                jobs=sum(row.jobs for row in rows),
                average_days=round(
                    sum(row.average_days * row.jobs for row in rows)
                    / max(sum(row.jobs for row in rows), 1),
                    2,
                ),
                worst_days=round(max(row.worst_days for row in rows), 2),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def turnaround_by_site(self, *, days: int = 90) -> list[SiteTurnaround]:
        """How long each site's jobs took, slowest site first.

        A delay that only one address shows is a fact about the address, not the workshop, and
        the shop-wide average cannot say which. Read beside the per-technician view, it tells a
        manager whether to change a route or a rota.
        """
        if days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        return [
            SiteTurnaround(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                jobs=int(row["jobs"] or 0),
                average_days=round(float(row["average_days"] or 0), 2),
                worst_days=round(float(row["worst_days"] or 0), 2),
            )
            for row in self._queries.turnaround_by_site(since=self._since(days))
        ]

    def turnaround_by_technician(self, *, days: int = 90) -> list[TechnicianTurnaround]:
        """How long each technician's jobs took from intake to release, slowest first.

        A job with hours from two people counts for both of them, because the shop cannot
        split a delay between two people and a technician who only sees the easy half of the
        work would otherwise look fast. Read beside the per-account view, this is the report
        that says whether a slow month was the work or the people.
        """
        if days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        return [
            TechnicianTurnaround(
                technician=str(row["technician"]),
                jobs=int(row["jobs"] or 0),
                average_days=round(float(row["average_days"] or 0), 2),
                worst_days=round(float(row["worst_days"] or 0), 2),
            )
            for row in self._queries.turnaround_by_technician(since=self._since(days))
        ]

    def turnaround_by_month(self, *, days: int = 90) -> list[TurnaroundMonth]:
        """The same turnaround, month by month, newest first.

        A month that went badly is a fact a manager can act on, and the average over a whole
        quarter can hide one. The month is the month of the release.
        """
        return [
            TurnaroundMonth(
                month=str(row["month"]),
                jobs=int(row["jobs"]),
                average_days=round(float(row["average_days"] or 0), 2),
                worst_days=round(float(row["worst_days"] or 0), 2),
            )
            for row in self._queries.turnaround_by_month(since=self._since(days))
        ]

    def maintenance_by_site(self, *, within_hours: float = 250.0) -> list[SiteMaintenance]:
        """The units coming due for a service, added up by site, soonest first.

        The per-unit list answers which machine; this answers where to send the fitter, which
        is the decision a day is planned on.
        """
        within = round(within_hours * 100)
        return [
            SiteMaintenance(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                units=int(row["units"]),
                soonest_remaining=Hours(int(row["soonest_hundredths"])),
            )
            for row in self._queries.maintenance_by_site(within_hundredths=within)
        ]

    def maintenance_by_model(self, *, within_hours: float = 250.0) -> list[ModelMaintenance]:
        """The units coming due for a service, added up by the model they are.

        The site board says where to send the fitter; this says what to load in the van. A model
        whose units all fall due together is a parts order and a service campaign, not a week of
        separate calls.
        """
        within = round(within_hours * 100)
        return [
            ModelMaintenance(
                manufacturer=str(row["manufacturer"]),
                model_code=str(row["model_code"]),
                units=int(row["units"]),
                soonest_remaining=Hours(int(row["soonest_hundredths"])),
            )
            for row in self._queries.maintenance_by_model(within_hundredths=within)
        ]

    def maintenance_due(self, *, within_hours: float = 250.0) -> list[MaintenanceRow]:
        """Units due a service within a number of running hours, soonest first."""
        within = round(within_hours * 100)
        return [
            MaintenanceRow(
                serial_number=str(row["serial_number"]),
                tag=str(row["tag"]),
                customer_code=str(row["customer_code"]),
                running=Hours(int(row["running_hundredths_hours"])),
                due_at=Hours(int(row["due_hundredths_hours"])),
                remaining=Hours(
                    int(row["due_hundredths_hours"]) - int(row["running_hundredths_hours"])
                ),
            )
            for row in self._queries.maintenance_due(within_hundredths=within)
        ]
