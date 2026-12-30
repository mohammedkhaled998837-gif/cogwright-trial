"""The crash log: what failed is recorded, and the report reads it back."""

from __future__ import annotations

import pytest

from cogwright.domain.crashes import CrashLog
from cogwright.specs.clock import FixedClock
from cogwright.store.audit import AuditTrail
from cogwright.store.crashes import CrashRepository
from cogwright.store.database import Database


@pytest.fixture
def log(database: Database, clock: FixedClock, audit: AuditTrail) -> CrashLog:
    return CrashLog(database, clock, audit)


def _record(database: Database, clock: FixedClock, reference: str = "01REF") -> None:
    CrashRepository(database).add(
        crash_id=reference,
        command="report.margin",
        message="RuntimeError: kaboom",
        traceback="Traceback (most recent call last): ...",
        actor="ops",
        occurred_at="2026-03-04T05:06:07.890Z",
    )


def test_a_crash_is_read_back_with_its_reference(
    database: Database, clock: FixedClock, log: CrashLog
) -> None:
    _record(database, clock)
    crashes = log.recent(days=30)
    assert len(crashes) == 1
    assert crashes[0].id == "01REF"
    assert crashes[0].command == "report.margin"
    assert crashes[0].message == "RuntimeError: kaboom"
    assert crashes[0].actor == "ops"


def test_a_crash_outside_the_window_is_not_reported(database: Database, clock: FixedClock) -> None:
    _record(database, clock)
    later = FixedClock(clock.now().replace(year=clock.now().year + 1))
    assert CrashLog(database, later, AuditTrail(database, later)).recent(days=30) == []


def test_an_empty_crash_log_is_an_empty_answer(log: CrashLog) -> None:
    assert log.recent(days=30) == []
