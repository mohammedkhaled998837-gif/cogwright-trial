"""The condition reading table: what it refuses before anything reaches the database."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import MeasurementKind
from cogwright.specs.errors import NotFoundError, ValidationError
from cogwright.specs.ids import new_id
from cogwright.specs.records.condition import READING_PREFIX, ConditionReading
from cogwright.store.audit import AuditTrail
from cogwright.store.condition import ConditionRepository
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def repository(database: Database) -> ConditionRepository:
    return ConditionRepository(database)


def _reading(unit_id: str, **overrides: object) -> ConditionReading:
    fields: dict[str, object] = {
        "id": new_id(READING_PREFIX),
        "unit_id": unit_id,
        "kind": MeasurementKind.VIBRATION_VELOCITY,
        "value_milli": 3_000,
        "taken_at": "2026-03-03T00:00:00.000Z",
        "taken_by": "tech",
    }
    fields.update(overrides)
    return ConditionReading(**fields)  # type: ignore[arg-type]


def test_a_reading_must_be_a_whole_number_of_thousandths(shop: Workshop) -> None:
    with pytest.raises(ValidationError, match="integer count of thousandths"):
        _reading(shop.unit.id, value_milli=3.5)


def test_a_reading_must_not_be_negative(shop: Workshop) -> None:
    with pytest.raises(ValidationError, match="negative"):
        _reading(shop.unit.id, value_milli=-1)


def test_a_reading_must_carry_a_known_kind(shop: Workshop) -> None:
    with pytest.raises(ValidationError, match="measurement kind"):
        _reading(shop.unit.id, kind="vibration")


def test_a_reading_is_stored_and_counted(shop: Workshop, repository: ConditionRepository) -> None:
    repository.add(_reading(shop.unit.id))
    assert repository.count() == 1


def test_a_limit_outside_the_allowed_range_is_refused(
    shop: Workshop, repository: ConditionRepository
) -> None:
    with pytest.raises(ValidationError, match="between 1 and 1000"):
        repository.list_for_unit(shop.unit.id, limit=0)


def test_asking_for_an_unknown_unit_is_a_lookup_failure(
    repository: ConditionRepository,
) -> None:
    with pytest.raises(NotFoundError, match="no such unit"):
        repository.unit_row("unit_01ARZ3NDEKTSV4RRFFQ69G5FAV")
