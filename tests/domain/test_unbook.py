"""Un-booking hours: the correction a shop makes most often, with a reason."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import RuleViolationError, ValidationError
from cogwright.specs.hours import Hours
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def _booked(shop: Workshop) -> tuple[str, str]:
    order_id = shop.diagnosed()
    line = shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech.ahmed",
        rate_class=shop.rate_class(),
        hours=Hours.parse("1.5"),
        performed_on="2026-03-03",
    )
    return order_id, line.id


def test_unbooking_takes_the_hours_off_the_job(shop: Workshop) -> None:
    order_id, line_id = _booked(shop)
    removed = shop.billing.unbook_labour(
        order_id, actor="manager", line_id=line_id, reason="booked against the wrong job"
    )
    assert removed.technician == "tech.ahmed"
    assert shop.billing.labour_lines(order_id) == []


def test_unbooking_is_audited_with_the_hours_and_the_reason(shop: Workshop) -> None:
    order_id, line_id = _booked(shop)
    shop.billing.unbook_labour(
        order_id, actor="manager", line_id=line_id, reason="technician was not there"
    )
    entries = AuditTrail(shop.database, shop.clock).history(entity="work_order", entity_id=order_id)
    assert next(entry.action for entry in entries) == "labour.unbook"
    assert entries[0].payload == {
        "technician": "tech.ahmed",
        "hours": "1.50",
        "amount": "67.50",
        "reason": "technician was not there",
    }


def test_unbooking_needs_a_reason(shop: Workshop) -> None:
    order_id, line_id = _booked(shop)
    with pytest.raises(ValidationError, match="needs a reason"):
        shop.billing.unbook_labour(order_id, actor="manager", line_id=line_id, reason=" ")


def test_unbooking_a_line_from_another_job_is_refused(shop: Workshop) -> None:
    _, line_id = _booked(shop)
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
        shop.billing.unbook_labour(other.id, actor="manager", line_id=line_id, reason="wrong")


def test_unbooking_after_the_customer_accepted_the_price_is_refused(shop: Workshop) -> None:
    order_id = shop.approved()
    line_id = shop.billing.labour_lines(order_id)[0].id
    with pytest.raises(RuleViolationError, match="accepted the price"):
        shop.billing.unbook_labour(order_id, actor="manager", line_id=line_id, reason="wrong")
    assert len(shop.billing.labour_lines(order_id)) == 1
