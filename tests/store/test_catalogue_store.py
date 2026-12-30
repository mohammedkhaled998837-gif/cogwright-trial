"""Catalogue and billing repositories: the SQL paths the services rely on."""

from __future__ import annotations

import pytest
from tests.factories import make_part

from cogwright.specs.enums import PartClass, RateClass
from cogwright.specs.errors import ConflictError, NotFoundError, ValidationError
from cogwright.specs.money import Money
from cogwright.specs.records.catalogue import LabourRate
from cogwright.store.catalogue import LabourRateRepository, PartRepository
from cogwright.store.database import Database


@pytest.fixture
def parts(database: Database) -> PartRepository:
    return PartRepository(database)


def test_part_round_trip_and_lookups(parts: PartRepository, database: Database) -> None:
    part = make_part()
    with database.transaction():
        parts.add(part)
    assert parts.get(part.id) == part
    assert parts.by_sku("brg-6205") == part
    assert parts.find_by_sku("nope") is None
    assert parts.count() == 1


def test_a_duplicate_sku_is_a_conflict(parts: PartRepository, database: Database) -> None:
    with database.transaction():
        parts.add(make_part())
    with pytest.raises(ConflictError, match="already exists"), database.transaction():
        parts.add(make_part())


def test_a_missing_part_is_not_found(parts: PartRepository) -> None:
    with pytest.raises(NotFoundError, match="no such part"):
        parts.get("part_01HF7YAT00000G40R40M30E209")
    with pytest.raises(NotFoundError, match="no such part"):
        parts.by_sku("NOPE")


def test_listing_filters_and_paging(parts: PartRepository, database: Database) -> None:
    with database.transaction():
        parts.add(make_part())
        parts.add(
            make_part(sku="SEAL-01", part_class=PartClass.SEAL, stock_on_hand=0, reorder_point=2)
        )
    assert [p.sku for p in parts.list(part_class=PartClass.SEAL)] == ["SEAL-01"]
    assert [p.sku for p in parts.list(active_only=True)] == ["BRG-6205", "SEAL-01"]
    assert [p.sku for p in parts.list(below_reorder_point=True)] == ["SEAL-01"]
    with pytest.raises(ValidationError, match="limit"):
        parts.list(limit=0)


def test_save_updates_the_price_list(parts: PartRepository, database: Database) -> None:
    part = make_part()
    with database.transaction():
        parts.add(part)
        saved = parts.save(make_part(id=part.id, unit_price=Money(2500), stock_on_hand=4))
    assert saved.unit_price == Money(2500)
    assert parts.get(part.id).stock_on_hand == 4


def test_adjust_stock_refuses_a_negative_shelf(parts: PartRepository, database: Database) -> None:
    part = make_part(stock_on_hand=2)
    with database.transaction():
        parts.add(part)
    with pytest.raises(ValidationError, match="below zero"), database.transaction():
        parts.adjust_stock(part.id, -3, updated_at="2026-03-04T05:06:07.890Z")
    with pytest.raises(ValidationError, match="whole number"), database.transaction():
        parts.adjust_stock(part.id, True, updated_at="2026-03-04T05:06:07.890Z")


def test_the_rate_card_is_upserted(database: Database) -> None:
    rates = LabourRateRepository(database)
    with pytest.raises(NotFoundError, match="no hourly rate"):
        rates.get(RateClass.STANDARD, "USD")
    with database.transaction():
        rates.set(_rate(4500))
        rates.set(_rate(5000))
    assert rates.get(RateClass.STANDARD, "USD").hourly_rate == Money(5000)
    assert [rate.rate_class for rate in rates.list()] == [RateClass.STANDARD]


def _rate(hourly: int) -> LabourRate:
    return LabourRate(
        rate_class=RateClass.STANDARD,
        hourly_rate=Money(hourly),
        updated_at="2026-03-04T05:06:07.890Z",
    )
