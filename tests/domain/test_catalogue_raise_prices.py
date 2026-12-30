"""Raising every part price at once: what moves, and what refuses."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import PartClass
from cogwright.specs.errors import RuleViolationError, ValidationError
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_the_price_moves_and_the_cost_does_not(shop: Workshop) -> None:
    """The cost is what the supplier charges; a shop raising its own prices cannot raise that."""
    raised = shop.catalogue.raise_prices(actor="manager", percent=10)

    assert [part.sku for part in raised] == ["BRG-6205"]
    assert raised[0].unit_price == Money(2310, "USD")
    assert raised[0].unit_cost == Money(1250, "USD")


def test_a_run_that_finds_nothing_to_raise_refuses(shop: Workshop) -> None:
    """A rise answered with zero parts changed is the wrong answer to a supplier's letter."""
    with pytest.raises(RuleViolationError, match="no active part"):
        shop.catalogue.raise_prices(actor="manager", percent=10, part_class=PartClass.SEAL)

    assert shop.catalogue.part_by_sku("BRG-6205").unit_price == Money(2100, "USD")


def test_a_percent_outside_the_range_is_refused(shop: Workshop) -> None:
    """A rise of nothing is not a rise, and one of more than double is a typo, not a decision."""
    for percent in (0, 101):
        with pytest.raises(ValidationError, match="1 to 100"):
            shop.catalogue.raise_prices(actor="manager", percent=percent)
