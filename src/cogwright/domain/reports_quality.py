"""What the shop got wrong: rework, faults that came back, and work not yet billed.

These read the floor for quality rather than for money or throughput, so they live together
instead of at the end of a reports module that had grown past a thousand lines.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from cogwright.domain.report_types import (
    ClassCover,
    DefectRepeat,
    ModelRepeat,
    PartCover,
    SiteRework,
    SiteUnbilled,
    StateUnbilled,
    TechnicianRework,
    TechnicianUnbilled,
    UnbilledWork,
    UnitRepeat,
)
from cogwright.specs.money import Money


class QualityReports:
    """The reports a manager reads to see whether the work held.

    Mixed into the report service, which supplies the queries, the clock and the currency.
    """

    _queries: Any
    currency: str

    #: Supplied by the report service this is mixed into.
    _since: Callable[..., str]

    def unbilled(self) -> UnbilledWork:
        """What the floor is holding that no invoice has been written for yet."""
        row = self._queries.unbilled_work()
        if row is None:
            return UnbilledWork(jobs=0, labour=Money(0), parts=Money(0), total=Money(0))
        labour = Money(int(row["labour_minor"]), self.currency)
        parts = Money(int(row["parts_minor"]), self.currency)
        return UnbilledWork(jobs=int(row["jobs"]), labour=labour, parts=parts, total=labour + parts)

    def unbilled_by_site(self) -> list[SiteUnbilled]:
        """Unbilled work per site, the site holding the most money first."""
        rows = []
        for row in self._queries.unbilled_by_site():
            labour = Money(int(row["labour_minor"]), self.currency)
            parts = Money(int(row["parts_minor"]), self.currency)
            rows.append(
                SiteUnbilled(
                    site_code=str(row["site_code"]),
                    site_name=str(row["site_name"]),
                    jobs=int(row["jobs"]),
                    labour=labour,
                    parts=parts,
                    total=labour + parts,
                )
            )
        return rows

    def cover_by_class(self, *, days: int = 90) -> list[ClassCover]:
        """Months of cover per part class, the class running out soonest first.

        A class nobody is fitting is left out, the same way a part nobody fits is: no use
        is no cover, not infinite cover.
        """
        rows = []
        for row in self._queries.cover_by_class(since=self._since(days)):
            used = int(row["used"])
            if used == 0:
                continue
            rows.append(
                ClassCover(
                    part_class=str(row["part_class"]),
                    parts=int(row["parts"]),
                    on_hand=int(row["on_hand"]),
                    used=used,
                    months=round(int(row["on_hand"]) / (used / (days / 30.0)), 1),
                )
            )
        rows.sort(key=lambda row: (row.months, row.part_class))
        return rows

    def repeat_faults_by_model(
        self, *, days: int = 365, within_days: int = 90, min_findings: int = 1
    ) -> list[ModelRepeat]:
        """The machine models a fault keeps coming back to, worst rate first.

        The unit view says which machine to replace; this says which model never to buy again,
        which is a decision made once and paid for over years.
        """
        return [
            ModelRepeat(
                manufacturer=str(row["manufacturer"]),
                model_code=str(row["model_code"]),
                findings=int(row["findings"]),
                repeats=int(row["repeats"]),
                rate=round(int(row["repeats"]) * 100.0 / int(row["findings"]), 1),
            )
            for row in self._queries.repeat_faults_by_model(
                since=self._since(days), within_days=within_days
            )
            if int(row["findings"]) >= max(min_findings, 1)
        ]

    def repeat_faults_by_unit(
        self, *, days: int = 365, within_days: int = 90, min_findings: int = 1
    ) -> list[UnitRepeat]:
        """The units a fault keeps coming back to, worst rate first."""
        return [
            UnitRepeat(
                serial_number=str(row["serial_number"]),
                findings=int(row["findings"]),
                repeats=int(row["repeats"]),
                rate=round(int(row["repeats"]) * 100.0 / int(row["findings"]), 1),
            )
            for row in self._queries.repeat_faults_by_unit(
                since=self._since(days), within_days=within_days
            )
            if int(row["findings"]) >= max(min_findings, 1)
        ]

    def unbilled_by_technician(self) -> list[TechnicianUnbilled]:
        """Unbilled work per technician, the one holding the most labour money first.

        The state board says what the work is waiting for; this says whose hours are sitting
        unbilled, which is a conversation with a person rather than a process.
        """
        return [
            TechnicianUnbilled(
                technician=str(row["technician"]),
                jobs=int(row["jobs"]),
                labour=Money(int(row["labour_minor"] or 0), self.currency),
            )
            for row in self._queries.unbilled_by_technician()
        ]

    def unbilled_by_state(self) -> list[StateUnbilled]:
        """Unbilled work per state, the state holding the most money first."""
        rows = []
        for row in self._queries.unbilled_by_state():
            labour = Money(int(row["labour_minor"]), self.currency)
            parts = Money(int(row["parts_minor"]), self.currency)
            rows.append(
                StateUnbilled(
                    state=str(row["state"]),
                    jobs=int(row["jobs"]),
                    labour=labour,
                    parts=parts,
                    total=labour + parts,
                )
            )
        return rows

    def stock_cover(
        self, *, days: int = 90, below_months: float = 2.0, at_reorder_point: bool = False
    ) -> list[PartCover]:
        """The parts whose shelf lasts fewer than `below_months` at the rate they are used.

        A part with nothing leaving it has no cover to report: dividing by no use would say
        the shelf lasts forever, which is true and useless, so it is left out.
        """
        rows: list[PartCover] = []
        for row in self._queries.stock_cover(since=self._since(days), window_days=days):
            used = int(row["used"])
            if used == 0:
                continue
            months = round(int(row["on_hand"]) / (used / (days / 30.0)), 1)
            reorder_point = int(row["reorder_point"])
            if at_reorder_point and int(row["on_hand"]) > reorder_point:
                continue
            if not at_reorder_point and months > below_months:
                continue
            rows.append(
                PartCover(
                    sku=str(row["sku"]),
                    name=str(row["name"]),
                    on_hand=int(row["on_hand"]),
                    used=used,
                    months=months,
                    value=Money(int(row["value_minor"]), self.currency),
                    reorder_point=reorder_point,
                )
            )
        rows.sort(key=lambda row: (row.months, row.sku))
        return rows

    def repeat_faults(
        self, *, days: int = 365, within_days: int = 90, min_findings: int = 1
    ) -> list[DefectRepeat]:
        """Fault codes found again on the same unit inside `within_days`, worst rate first.

        The rate is a percentage of the findings of that code, so a code seen four times and
        repeated twice reads 50% beside one seen forty times and repeated four, at 10%.
        """
        return [
            DefectRepeat(
                defect_code=str(row["defect_code"]),
                findings=int(row["findings"]),
                repeats=int(row["repeats"]),
                rate=round(int(row["repeats"]) * 100.0 / int(row["findings"]), 1),
            )
            for row in self._queries.repeat_faults(since=self._since(days), within_days=within_days)
            if int(row["findings"]) >= max(min_findings, 1)
        ]

    def rework_by_site(
        self, *, days: int = 90, within_days: int = 30, min_releases: int = 1
    ) -> list[SiteRework]:
        """Releases per site and how many came back, worst rate first.

        The technician view says whose repair did not hold; this says where. A site whose
        machines keep returning is a condition problem at an address, which is a conversation
        about the plant rather than about a person.
        """
        return [
            SiteRework(
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                releases=int(row["releases"]),
                reworks=int(row["reworks"]),
                rate=round(int(row["reworks"]) * 100.0 / int(row["releases"]), 1),
                average_days_to_return=round(float(row["average_days_to_return"] or 0), 2),
            )
            for row in self._queries.rework_by_site(
                since=self._since(days), within_days=within_days
            )
            if int(row["releases"]) >= max(min_releases, 1)
        ]

    def rework(
        self, *, days: int = 90, within_days: int = 30, min_releases: int = 1
    ) -> list[TechnicianRework]:
        """Releases per technician and how many came back inside `within_days`, worst first.

        The rate is a percentage of that technician's own releases, not of the shop's, so a
        technician who handled four jobs and saw one return reads 25% beside a colleague
        who handled forty and saw two read 5%. `min_releases` leaves out the people whose
        handful of jobs makes the rate say more about luck than about the work.
        """
        return [
            TechnicianRework(
                technician=str(row["technician"]),
                releases=int(row["releases"]),
                reworks=int(row["reworks"]),
                rate=round(int(row["reworks"]) * 100.0 / int(row["releases"]), 1),
                average_days_to_return=round(float(row["average_days_to_return"] or 0), 2),
            )
            for row in self._queries.rework_by_technician(
                since=self._since(days), within_days=within_days
            )
            if int(row["releases"]) >= max(min_releases, 1)
        ]
