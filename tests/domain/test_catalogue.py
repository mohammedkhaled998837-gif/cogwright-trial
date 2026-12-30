"""Catalogue rules: one price list, honest stock, a supersession chain."""

from __future__ import annotations

import pytest

from cogwright.domain.catalogue import CatalogueService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import PartClass, RateClass
from cogwright.specs.errors import ConflictError, RuleViolationError
from cogwright.specs.money import Money
from cogwright.specs.records.catalogue import Part
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def catalogue(database: Database, clock: FixedClock, audit: AuditTrail) -> CatalogueService:
    return CatalogueService(database, clock, audit)


def _add(catalogue: CatalogueService, sku: str = "BRG-6205", **overrides: object) -> Part:
    fields: dict[str, object] = {
        "actor": "storekeeper",
        "sku": sku,
        "name": "Ball bearing 6205",
        "part_class": PartClass.BEARING,
        "unit_cost": Money(1250),
        "unit_price": Money(2100),
        "stock_on_hand": 10,
        "reorder_point": 4,
    }
    fields.update(overrides)
    return catalogue.register_part(**fields)  # type: ignore[arg-type]


def test_registering_a_part_audits_it(catalogue: CatalogueService, audit: AuditTrail) -> None:
    part = _add(catalogue)
    assert catalogue.part_by_sku("brg-6205") == part
    assert audit.history(entity="part", entity_id=part.id)[0].action == "part.register"


def test_a_duplicate_sku_is_a_conflict(catalogue: CatalogueService) -> None:
    _add(catalogue)
    with pytest.raises(ConflictError, match="already exists"):
        _add(catalogue, sku="brg-6205")


def test_listing_filters_by_class_and_stock(catalogue: CatalogueService) -> None:
    _add(catalogue, sku="BRG-6205", stock_on_hand=1, reorder_point=4)
    _add(catalogue, sku="SEAL-01", part_class=PartClass.SEAL, stock_on_hand=9)
    assert [p.sku for p in catalogue.parts(part_class=PartClass.SEAL)] == ["SEAL-01"]
    assert [p.sku for p in catalogue.parts(below_reorder_point=True)] == ["BRG-6205"]
    assert len(catalogue.parts()) == 2


def test_updating_a_part_records_the_change(catalogue: CatalogueService, audit: AuditTrail) -> None:
    part = _add(catalogue)
    updated = catalogue.update_part(part.id, actor="buyer", unit_price=Money(2400))
    assert updated.unit_price == Money(2400)
    assert audit.history(entity="part", entity_id=part.id)[0].payload == {"unit_price": "USD 24.00"}


def test_updating_nothing_is_refused(catalogue: CatalogueService) -> None:
    part = _add(catalogue)
    with pytest.raises(ConflictError, match="nothing to change"):
        catalogue.update_part(part.id, actor="buyer")


def test_stock_moves_by_a_signed_quantity(catalogue: CatalogueService) -> None:
    part = _add(catalogue)
    assert (
        catalogue.adjust_stock(part.id, actor="store", delta=-4, reason="issued").stock_on_hand == 6
    )
    assert (
        catalogue.adjust_stock(part.id, actor="store", delta=6, reason="delivery").stock_on_hand
        == 12
    )


def test_stock_cannot_go_negative(catalogue: CatalogueService) -> None:
    part = _add(catalogue)
    with pytest.raises(Exception, match="below zero"):
        catalogue.adjust_stock(part.id, actor="store", delta=-11, reason="issued")


def test_supersession_points_at_the_replacement(catalogue: CatalogueService) -> None:
    old = _add(catalogue, sku="BRG-6205")
    new = _add(catalogue, sku="BRG-6205-2RS")
    retired = catalogue.supersede(actor="buyer", old_sku="BRG-6205", new_sku="BRG-6205-2RS")
    assert retired.superseded_by == new.id
    assert retired.is_active is False
    assert catalogue.replace_part("BRG-6205") == new
    with pytest.raises(RuleViolationError, match="already superseded"):
        catalogue.supersede(actor="buyer", old_sku="BRG-6205", new_sku="BRG-6205-2RS")
    assert old.id != new.id


def test_a_part_cannot_supersede_itself(catalogue: CatalogueService) -> None:
    _add(catalogue)
    with pytest.raises(RuleViolationError, match="cannot supersede itself"):
        catalogue.supersede(actor="buyer", old_sku="BRG-6205", new_sku="BRG-6205")


def test_rates_are_set_and_read_back(catalogue: CatalogueService, audit: AuditTrail) -> None:
    rate = catalogue.set_rate(
        actor="manager", rate_class=RateClass.STANDARD, hourly_rate=Money(4500)
    )
    assert catalogue.rate(RateClass.STANDARD, "USD") == rate
    assert [r.rate_class for r in catalogue.rates()] == [RateClass.STANDARD]
    assert audit.history(entity="labour_rate")[0].payload["hourly_rate"] == "45.00"


def test_a_rate_is_held_per_currency(catalogue: CatalogueService) -> None:
    """A shop billing in two currencies sets the rate twice, and each job gets its own."""
    dollars = catalogue.set_rate(
        actor="manager", rate_class=RateClass.STANDARD, hourly_rate=Money(4500)
    )
    pounds = catalogue.set_rate(
        actor="manager",
        rate_class=RateClass.STANDARD,
        hourly_rate=Money(3600, currency="EGP"),
    )

    assert catalogue.rate(RateClass.STANDARD, "USD") == dollars
    assert catalogue.rate(RateClass.STANDARD, "EGP") == pounds
    assert len(catalogue.rates()) == 2
    assert [r.currency for r in catalogue.rates("EGP")] == ["EGP"]


def test_a_rate_in_another_currency_is_not_a_rate(catalogue: CatalogueService) -> None:
    catalogue.set_rate(actor="manager", rate_class=RateClass.STANDARD, hourly_rate=Money(4500))

    with pytest.raises(RuleViolationError, match="in that currency"):
        catalogue.rate(RateClass.STANDARD, "EGP")


def test_a_missing_rate_is_reported_as_a_rule_violation(catalogue: CatalogueService) -> None:
    with pytest.raises(RuleViolationError, match="no hourly rate"):
        catalogue.rate(RateClass.FIELD, "USD")


def test_every_mutable_field_can_be_changed(catalogue: CatalogueService) -> None:
    part = _add(catalogue)
    updated = catalogue.update_part(
        part.id,
        actor="buyer",
        name="Sealed bearing",
        unit_cost=Money(1400),
        unit_price=Money(2500),
        reorder_point=6,
        is_active=False,
    )
    assert updated.name == "Sealed bearing"
    assert updated.unit_cost == Money(1400)
    assert updated.reorder_point == 6
    assert updated.is_active is False
    assert catalogue.part(part.id) == updated
