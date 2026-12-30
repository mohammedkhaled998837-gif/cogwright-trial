"""Un-fitting: putting a part back on the shelf, and when that is refused."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import RuleViolationError, ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def _fitted(shop: Workshop, quantity: int = 2) -> tuple[str, str]:
    order_id = shop.diagnosed()
    line = shop.billing.fit_part(order_id, actor="tech", sku="BRG-6205", quantity=quantity)
    return order_id, line.id


def test_unfitting_all_of_a_part_puts_it_back_and_drops_the_line(shop: Workshop) -> None:
    order_id, line_id = _fitted(shop)
    assert shop.catalogue.part_by_sku("BRG-6205").stock_on_hand == 8
    left = shop.billing.unfit_part(order_id, actor="tech", line_id=line_id, reason="wrong size")
    assert left is None
    assert shop.catalogue.part_by_sku("BRG-6205").stock_on_hand == 10
    assert shop.billing.part_lines(order_id) == []


def test_unfitting_some_of_a_part_leaves_the_rest_on_the_job(shop: Workshop) -> None:
    order_id, line_id = _fitted(shop, quantity=3)
    left = shop.billing.unfit_part(
        order_id, actor="tech", line_id=line_id, reason="one was the wrong size", quantity=1
    )
    assert left is not None
    assert left.quantity == 2
    assert shop.catalogue.part_by_sku("BRG-6205").stock_on_hand == 8
    assert [line.quantity for line in shop.billing.part_lines(order_id)] == [2]


def test_unfitting_is_audited_with_its_reason(shop: Workshop) -> None:
    order_id, line_id = _fitted(shop)
    shop.billing.unfit_part(order_id, actor="tech", line_id=line_id, reason="wrong size")
    entries = AuditTrail(shop.database, shop.clock).history(entity="work_order", entity_id=order_id)
    assert next(entry.action for entry in entries) == "part.unfit"
    assert entries[0].payload == {
        "sku": "BRG-6205",
        "quantity": 2,
        "reason": "wrong size",
        "stock_after": 10,
    }


def test_unfitting_needs_a_reason(shop: Workshop) -> None:
    order_id, line_id = _fitted(shop)
    with pytest.raises(ValidationError, match="needs a reason"):
        shop.billing.unfit_part(order_id, actor="tech", line_id=line_id, reason="  ")


def test_unfitting_more_than_was_fitted_is_refused(shop: Workshop) -> None:
    order_id, line_id = _fitted(shop, quantity=1)
    with pytest.raises(ValidationError, match="between one and what was fitted") as raised:
        shop.billing.unfit_part(
            order_id, actor="tech", line_id=line_id, reason="too many", quantity=2
        )
    assert raised.value.context["fitted"] == 1


def test_unfitting_a_line_from_another_job_is_refused(shop: Workshop) -> None:
    _, line_id = _fitted(shop)
    unit = shop.equipment.register_unit(
        actor="ops",
        model_id=shop.unit.model_id,
        site_id=shop.unit.site_id,
        serial_number="SN-2",
        commissioned_at="2023-01-01T00:00:00.000Z",
        warranty_months=12,
    )
    other = shop.orders.open(actor="ops", unit_id=unit.id, reported_fault="noisy")
    shop.orders.record_finding(
        other.id,
        actor="tech",
        defect_code=shop.first_defect(),
        severity=shop.severity(),
        description="drive end bearing rough",
    )
    shop.orders.diagnose(other.id, actor="ops")
    with pytest.raises(RuleViolationError, match="belongs to another job"):
        shop.billing.unfit_part(other.id, actor="tech", line_id=line_id, reason="wrong job")


def test_unfitting_after_the_customer_accepted_the_price_is_refused(shop: Workshop) -> None:
    order_id = shop.approved()
    line_id = shop.billing.part_lines(order_id)[0].id
    with pytest.raises(RuleViolationError, match="accepted the price") as raised:
        shop.billing.unfit_part(order_id, actor="tech", line_id=line_id, reason="wrong size")
    assert raised.value.context["revision"] == 1
    assert shop.catalogue.part_by_sku("BRG-6205").stock_on_hand == 8


def test_unfitting_before_diagnosis_is_refused(shop: Workshop) -> None:
    order = shop.orders.open(actor="ops", unit_id=shop.unit.id)
    with pytest.raises(RuleViolationError, match="from diagnosis onwards"):
        shop.billing.unfit_part(
            order.id, actor="tech", line_id="pln_01J8Z0K4M2V7Q3R5T9W2X4Y6ZB", reason="too early"
        )
