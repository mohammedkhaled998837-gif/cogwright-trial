"""Shared fixtures: a private database per test, a frozen clock, an audit trail."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cogwright.specs.clock import FixedClock, SystemClock
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database, DatabaseConfig
from cogwright.store.migrations import apply
from tests.desk_day import desk_now


@pytest.fixture(autouse=True)
def desk_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(SystemClock, "now", lambda _clock: desk_now())


#: 2026-03-04T05:06:07.890Z, the instant every deterministic test runs at.
FIXED_INSTANT = datetime(2026, 3, 4, 5, 6, 7, 890_000, tzinfo=timezone.utc)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(FIXED_INSTANT)


@pytest.fixture
def empty_database(tmp_path: Path) -> Iterator[Database]:
    """A database file that exists but has no schema yet."""
    database = Database(DatabaseConfig(path=tmp_path / "cogwright.db"))
    database.open()
    try:
        yield database
    finally:
        database.close()


@pytest.fixture
def database(empty_database: Database, clock: FixedClock) -> Database:
    """A database at the current schema version."""
    apply(empty_database, clock)
    return empty_database


@pytest.fixture
def audit(database: Database, clock: FixedClock) -> AuditTrail:
    return AuditTrail(database, clock)
