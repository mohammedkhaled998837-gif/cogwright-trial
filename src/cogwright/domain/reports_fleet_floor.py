"""The fleet side of the floor reports: what is on the shelf and what it is due."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from cogwright.domain.report_types_fleet import FleetModel, SiteFleet, StatusFleet
from cogwright.specs.money import Money


class FleetReports:
    """The fleet reports, mixed into the floor reports."""

    _queries: Any
    currency: str
    _money: Callable[[int | None], Money]

    def fleet_by_status(self) -> list[StatusFleet]:
        """The machines counted by status, the biggest group first.

        A shop with twenty machines in service and nine stored has a fleet; one with twenty
        stored and nine in service has a yard.
        """
        return [
            StatusFleet(
                status=str(row["status"]),
                units=int(row["units"] or 0),
                sites=int(row["sites"] or 0),
            )
            for row in self._queries.fleet_by_status()
        ]

    def fleet_by_site(self) -> list[SiteFleet]:
        """The machines at each site, the site with the most of them first.

        The model view says what the shop stocks for; this says where the machines stand,
        which is what decides the route and the van.
        """
        return [
            SiteFleet(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                units=int(row["units"] or 0),
                in_service=int(row["in_service"] or 0),
                jobs=int(row["jobs"] or 0),
                invoiced=self._money(row["invoiced_minor"]),
            )
            for row in self._queries.fleet_by_site()
        ]

    def fleet_by_model(self) -> list[FleetModel]:
        """The machines on the shop's books per model, with the jobs and the money on them.

        A shop that services forty of one pump and one of another stocks for the forty. The
        invoiced figure is what was billed against those machines, so a model with many jobs
        and no bill is work in progress rather than a model that earns nothing.
        """
        return [
            FleetModel(
                manufacturer=str(row["manufacturer"]),
                model_code=str(row["model_code"]),
                units=int(row["units"] or 0),
                in_service=int(row["in_service"] or 0),
                jobs=int(row["jobs"] or 0),
                invoiced=self._money(row["invoiced_minor"]),
            )
            for row in self._queries.fleet_by_model()
        ]
