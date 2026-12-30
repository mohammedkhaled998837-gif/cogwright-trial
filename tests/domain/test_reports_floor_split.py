"""The floor reports are three mixins now: the fleet, the open work and the timing."""

from __future__ import annotations

from tests.workshop import Workshop

from cogwright.domain.reports import ReportService
from cogwright.domain.reports_fleet_floor import FleetReports
from cogwright.domain.reports_wip_floor import WipReports
from cogwright.specs.clock import FixedClock
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


def test_the_floor_service_carries_both_mixins(database: Database, clock: FixedClock) -> None:
    reports = ReportService(database, clock, "USD")
    assert isinstance(reports, FleetReports)
    assert isinstance(reports, WipReports)
    assert callable(reports.fleet_by_status)
    assert callable(reports.work_in_progress)


def test_an_empty_shop_has_no_fleet_and_no_open_work(database: Database, clock: FixedClock) -> None:
    reports = ReportService(database, clock, "USD")
    assert reports.fleet_by_status() == []
    assert reports.work_in_progress() == []
    assert reports.intake_by_month() == []


def test_the_fleet_is_read_through_the_mixin(database: Database, clock: FixedClock) -> None:
    shop = Workshop(database, clock, AuditTrail(database, clock))
    shop.released()
    models = ReportService(database, clock, "USD").fleet_by_model()
    assert models
    assert models[0].units == 1
