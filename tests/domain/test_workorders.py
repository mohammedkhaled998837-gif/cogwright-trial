"""Work order rules: one job per unit, a fixed graph, and who pays."""

from __future__ import annotations

import pytest

from cogwright.domain.billing import BillingService
from cogwright.domain.catalogue import CatalogueService
from cogwright.domain.customers import CustomerService
from cogwright.domain.equipment import EquipmentService
from cogwright.domain.sites import SiteService
from cogwright.domain.workorders import ALLOWED_TRANSITIONS, HOLDABLE, WorkOrderService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import (
    DefectCode,
    RateClass,
    Severity,
    UnitStatus,
    WarrantyOutcome,
    WorkOrderState,
)
from cogwright.specs.errors import ConflictError, RuleViolationError, ValidationError
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money
from cogwright.specs.records.work import WorkOrder
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def services(
    database: Database, clock: FixedClock, audit: AuditTrail
) -> tuple[EquipmentService, WorkOrderService]:
    return EquipmentService(database, clock, audit), WorkOrderService(database, clock, audit)


@pytest.fixture
def unit_id(
    database: Database,
    clock: FixedClock,
    audit: AuditTrail,
    services: tuple[EquipmentService, WorkOrderService],
) -> str:
    equipment, _ = services
    customer = CustomerService(database, clock, audit).create(
        actor="ops", code="ACME", name="Acme Water", currency="USD"
    )
    site = SiteService(database, clock, audit).create(
        actor="ops", customer_id=customer.id, code="MAIN", name="Main", country="EG"
    )
    model = equipment.register_model(
        actor="ops",
        manufacturer="Grundfos",
        model_code="NK-65",
        service_interval=Hours.parse("4000"),
    )
    unit = equipment.register_unit(
        actor="ops",
        model_id=model.id,
        site_id=site.id,
        serial_number="SN-1001",
        commissioned_at="2026-01-04T00:00:00.000Z",
        warranty_months=24,
    )
    return unit.id


def test_opening_a_job_takes_the_unit_into_the_shop(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str, audit: AuditTrail
) -> None:
    equipment, orders = services
    order = orders.open(actor="ops", unit_id=unit_id, reported_fault="noisy bearing")
    assert order.state is WorkOrderState.DRAFT
    assert order.number == "WO-2026-00001"
    assert order.warranty_outcome is WarrantyOutcome.IN_WARRANTY
    assert order.currency == "USD"
    assert equipment.unit(unit_id).status is UnitStatus.IN_SHOP
    entry = audit.history(entity="work_order", entity_id=order.id)[0]
    assert entry.action == "work_order.open"
    assert entry.payload["warranty"] == "in_warranty"


def test_numbers_come_from_the_sequence(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    _, orders = services
    first = orders.open(actor="ops", unit_id=unit_id)
    orders.transition(first.id, actor="ops", target=WorkOrderState.CANCELLED)
    second = orders.open(actor="ops", unit_id=unit_id)
    assert (first.number, second.number) == ("WO-2026-00001", "WO-2026-00002")


def test_a_unit_cannot_have_two_open_jobs(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    _, orders = services
    first = orders.open(actor="ops", unit_id=unit_id)
    with pytest.raises(ConflictError, match="already has an open work order") as raised:
        orders.open(actor="ops", unit_id=unit_id)
    assert raised.value.context["number"] == first.number


def test_a_scrapped_unit_cannot_be_taken_in(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    equipment, orders = services
    equipment.change_status(unit_id, actor="ops", status=UnitStatus.SCRAPPED)
    with pytest.raises(RuleViolationError, match="scrapped unit"):
        orders.open(actor="ops", unit_id=unit_id)


def test_the_first_finding_moves_a_draft_job_into_intake(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    _, orders = services
    order = orders.open(actor="ops", unit_id=unit_id)
    updated, finding = orders.record_finding(
        order.id,
        actor="tech.ahmed",
        defect_code=DefectCode.BEARING_WEAR,
        severity=Severity.MAJOR,
        description="drive-end bearing rough when turned by hand",
    )
    assert updated.state is WorkOrderState.INTAKE
    assert finding.recorded_by == "tech.ahmed"
    assert orders.findings(order.id) == [finding]


def test_a_duplicate_finding_is_refused(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    _, orders = services
    order = orders.open(actor="ops", unit_id=unit_id)
    payload = {
        "actor": "tech",
        "defect_code": DefectCode.SEAL_LEAK,
        "severity": Severity.MODERATE,
        "description": "weeping at the gland",
    }
    orders.record_finding(order.id, **payload)  # type: ignore[arg-type]
    with pytest.raises(ConflictError, match="already recorded"):
        orders.record_finding(order.id, **payload)  # type: ignore[arg-type]


def test_no_fault_found_beside_a_fault_is_refused(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    """A job that found a fault did not find nothing, and the record must not say both."""
    _, orders = services
    order = orders.open(actor="ops", unit_id=unit_id)
    orders.record_finding(
        order.id,
        actor="tech",
        defect_code=DefectCode.SEAL_LEAK,
        severity=Severity.MODERATE,
        description="weeping at the gland",
    )

    with pytest.raises(RuleViolationError, match="no fault found beside a fault"):
        orders.record_finding(
            order.id,
            actor="tech",
            defect_code=DefectCode.NO_FAULT_FOUND,
            severity=Severity.MINOR,
            description="nothing wrong after all",
        )


def test_a_fault_beside_no_fault_found_is_refused(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    """The same rule from the other side: the job was already closed as faultless."""
    _, orders = services
    order = orders.open(actor="ops", unit_id=unit_id)
    orders.record_finding(
        order.id,
        actor="tech",
        defect_code=DefectCode.NO_FAULT_FOUND,
        severity=Severity.MINOR,
        description="nothing wrong on inspection",
    )

    with pytest.raises(RuleViolationError, match="already recorded as having no fault"):
        orders.record_finding(
            order.id,
            actor="tech",
            defect_code=DefectCode.CORROSION,
            severity=Severity.MINOR,
            description="light corrosion on the casing",
        )


def test_findings_are_refused_once_the_job_is_quoted(
    services: tuple[EquipmentService, WorkOrderService],
    billing: BillingService,
    unit_id: str,
) -> None:
    _, orders = services
    order = _drive_to(orders, billing, unit_id, WorkOrderState.QUOTED)
    with pytest.raises(RuleViolationError, match="before the job is quoted"):
        orders.record_finding(
            order.id,
            actor="tech",
            defect_code=DefectCode.CORROSION,
            severity=Severity.MINOR,
            description="surface rust on the casing",
        )


def test_a_job_needs_a_finding_before_diagnosis(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    _, orders = services
    order = orders.open(actor="ops", unit_id=unit_id)
    with pytest.raises(RuleViolationError, match="only a job in intake"):
        orders.diagnose(order.id, actor="ops")
    orders.record_finding(
        order.id,
        actor="tech",
        defect_code=DefectCode.IMBALANCE,
        severity=Severity.MAJOR,
        description="1x running speed dominant",
    )
    diagnosed = orders.diagnose(order.id, actor="ops")
    assert diagnosed.state is WorkOrderState.DIAGNOSED


def test_a_job_cannot_skip_a_stage(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    _, orders = services
    order = orders.open(actor="ops", unit_id=unit_id)
    with pytest.raises(RuleViolationError, match="not allowed") as raised:
        orders.transition(order.id, actor="ops", target=WorkOrderState.RELEASED)
    assert raised.value.context["allowed"] == ["cancelled", "intake"]


def test_releasing_a_job_returns_the_unit_to_service(
    services: tuple[EquipmentService, WorkOrderService],
    billing: BillingService,
    unit_id: str,
) -> None:
    equipment, orders = services
    order = _drive_to(orders, billing, unit_id, WorkOrderState.INSPECTION)
    released = orders.transition(order.id, actor="ops", target=WorkOrderState.RELEASED)
    assert released.state is WorkOrderState.RELEASED
    assert equipment.unit(unit_id).status is UnitStatus.IN_SERVICE


def test_closing_a_job_stamps_the_day_it_ended(
    services: tuple[EquipmentService, WorkOrderService],
    billing: BillingService,
    unit_id: str,
) -> None:
    _, orders = services
    order = _drive_to(orders, billing, unit_id, WorkOrderState.INVOICED, pay=True)
    closed = orders.transition(order.id, actor="ops", target=WorkOrderState.CLOSED)
    assert closed.closed_at == "2026-03-04T05:06:07.890Z"
    assert not closed.is_open
    with pytest.raises(RuleViolationError, match="not allowed"):
        orders.transition(order.id, actor="ops", target=WorkOrderState.IN_PROGRESS)


def test_cancelling_returns_the_unit_and_closes_the_job(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    equipment, orders = services
    order = orders.open(actor="ops", unit_id=unit_id)
    cancelled = orders.transition(order.id, actor="ops", target=WorkOrderState.CANCELLED)
    assert cancelled.closed_at is not None
    assert equipment.unit(unit_id).status is UnitStatus.IN_SERVICE


def test_holding_remembers_where_to_resume(
    services: tuple[EquipmentService, WorkOrderService],
    billing: BillingService,
    unit_id: str,
) -> None:
    _, orders = services
    order = _drive_to(orders, billing, unit_id, WorkOrderState.APPROVED)
    held = orders.hold(order.id, actor="ops", reason="customer has not released the purchase order")
    assert held.state is WorkOrderState.ON_HOLD
    assert held.held_from_state is WorkOrderState.APPROVED
    with pytest.raises(RuleViolationError, match="resumed, not moved"):
        orders.transition(order.id, actor="ops", target=WorkOrderState.IN_PROGRESS)
    resumed = orders.resume(order.id, actor="ops")
    assert resumed.state is WorkOrderState.APPROVED
    assert resumed.held_from_state is None


def test_only_holdable_states_can_be_held(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    _, orders = services
    order = orders.open(actor="ops", unit_id=unit_id)
    with pytest.raises(RuleViolationError, match="cannot be held"):
        orders.hold(order.id, actor="ops", reason="waiting")
    assert WorkOrderState.DRAFT not in HOLDABLE


def test_only_a_held_job_can_be_resumed(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    _, orders = services
    order = orders.open(actor="ops", unit_id=unit_id)
    with pytest.raises(RuleViolationError, match="only a job on hold"):
        orders.resume(order.id, actor="ops")


def test_warranty_expiry_comes_from_commissioning_date(
    database: Database, clock: FixedClock, audit: AuditTrail
) -> None:
    equipment = EquipmentService(database, clock, audit)
    orders = WorkOrderService(database, clock, audit)
    customer = CustomerService(database, clock, audit).create(
        actor="ops", code="ACME", name="Acme Water"
    )
    site = SiteService(database, clock, audit).create(
        actor="ops", customer_id=customer.id, code="MAIN", name="Main", country="EG"
    )
    model = equipment.register_model(
        actor="ops",
        manufacturer="Grundfos",
        model_code="NK-65",
        service_interval=Hours.parse("4000"),
    )
    expired = equipment.register_unit(
        actor="ops",
        model_id=model.id,
        site_id=site.id,
        serial_number="SN-OLD",
        commissioned_at="2023-01-01T00:00:00.000Z",
        warranty_months=24,
    )
    unknown = equipment.register_unit(
        actor="ops", model_id=model.id, site_id=site.id, serial_number="SN-NEW"
    )
    assert orders.warranty_outcome(expired.id) is WarrantyOutcome.OUT_OF_WARRANTY
    assert orders.warranty_outcome(unknown.id) is WarrantyOutcome.OUT_OF_WARRANTY


def test_every_state_appears_in_the_graph() -> None:
    assert set(ALLOWED_TRANSITIONS) == set(WorkOrderState)
    assert ALLOWED_TRANSITIONS[WorkOrderState.CANCELLED] == frozenset()
    assert ALLOWED_TRANSITIONS[WorkOrderState.CLOSED] == frozenset()


def test_a_blank_actor_is_refused(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    _, orders = services
    with pytest.raises(ValidationError, match="actor"):
        orders.open(actor=" ", unit_id=unit_id)


def test_listing_filters_by_state_and_customer(
    services: tuple[EquipmentService, WorkOrderService], unit_id: str
) -> None:
    _, orders = services
    order = orders.open(actor="ops", unit_id=unit_id)
    assert orders.count() == 1
    assert orders.count(state=WorkOrderState.DRAFT) == 1
    assert orders.list(state=WorkOrderState.DRAFT) == [order]
    assert orders.list(state=WorkOrderState.CLOSED) == []
    assert orders.list(customer_id=order.customer_id) == [order]


@pytest.fixture
def billing(database: Database, clock: FixedClock, audit: AuditTrail) -> BillingService:
    """A billing service with a rate on the card, so work can be quoted and billed."""
    CatalogueService(database, clock, audit).set_rate(
        actor="manager", rate_class=RateClass.STANDARD, hourly_rate=Money(4500)
    )
    return BillingService(database, clock, audit, tax_rate_basis_points=1450)


def _drive_to(
    orders: WorkOrderService,
    billing: BillingService,
    unit_id: str,
    target: WorkOrderState,
    *,
    pay: bool = False,
) -> WorkOrder:
    """Walk a job along the legal path until it reaches `target`.

    The quoted, approved and invoiced states are reached by billing the work, because a
    state that claims a document exists is only true when one does.
    """
    order = orders.open(actor="ops", unit_id=unit_id)
    orders.record_finding(
        order.id,
        actor="tech",
        defect_code=DefectCode.BEARING_WEAR,
        severity=Severity.MAJOR,
        description="drive-end bearing rough",
    )
    orders.diagnose(order.id, actor="ops")
    if target is WorkOrderState.DIAGNOSED:
        return orders.get(order.id)
    billing.book_labour(
        order.id,
        actor="tech",
        technician="tech.ahmed",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    billing.issue_quotation(order.id, actor="ops")
    if target is WorkOrderState.QUOTED:
        return orders.get(order.id)
    billing.accept_quotation(order.id, actor="ops")
    if target is WorkOrderState.APPROVED:
        return orders.get(order.id)
    for state in (
        WorkOrderState.IN_PROGRESS,
        WorkOrderState.INSPECTION,
        WorkOrderState.RELEASED,
    ):
        if orders.get(order.id).state is target:
            return orders.get(order.id)
        orders.transition(order.id, actor="ops", target=state)
    invoice = billing.invoice(order.id, actor="ops")
    if pay and invoice.total.minor > 0:
        # A job covered by warranty is invoiced at nothing, and needs no payment.
        billing.pay(invoice.number, actor="ops", amount=invoice.total)
    if target is WorkOrderState.INVOICED:
        return orders.get(order.id)
    return orders.transition(order.id, actor="ops", target=target)


def test_waiting_for_parts_is_a_round_trip(
    services: tuple[EquipmentService, WorkOrderService],
    billing: BillingService,
    unit_id: str,
) -> None:
    _, orders = services
    order = _drive_to(orders, billing, unit_id, WorkOrderState.IN_PROGRESS)
    waiting = orders.transition(order.id, actor="ops", target=WorkOrderState.AWAITING_PARTS)
    assert waiting.state is WorkOrderState.AWAITING_PARTS
    back = orders.transition(order.id, actor="ops", target=WorkOrderState.IN_PROGRESS)
    assert back.state is WorkOrderState.IN_PROGRESS
    assert orders.by_number(order.number) == back


def test_findings_may_be_added_after_diagnosis(
    services: tuple[EquipmentService, WorkOrderService],
    billing: BillingService,
    unit_id: str,
) -> None:
    _, orders = services
    order = _drive_to(orders, billing, unit_id, WorkOrderState.DIAGNOSED)
    updated, finding = orders.record_finding(
        order.id,
        actor="tech",
        defect_code=DefectCode.MISALIGNMENT,
        severity=Severity.MINOR,
        description="coupling offset 0.3 mm",
    )
    assert updated.state is WorkOrderState.DIAGNOSED
    assert len(orders.findings(order.id)) == 2
    assert finding.severity is Severity.MINOR


@pytest.mark.parametrize(
    ("target", "command"),
    [
        (WorkOrderState.QUOTED, "billing quote"),
        (WorkOrderState.APPROVED, "billing accept"),
        (WorkOrderState.INVOICED, "billing invoice"),
    ],
)
def test_a_documented_state_cannot_be_claimed_by_moving_the_job(
    services: tuple[EquipmentService, WorkOrderService],
    billing: BillingService,
    unit_id: str,
    target: WorkOrderState,
    command: str,
) -> None:
    """A state that says a document exists is only true when one does."""
    _, orders = services
    order = _drive_to(orders, billing, unit_id, WorkOrderState.DIAGNOSED)
    with pytest.raises(RuleViolationError, match="reached by billing the job") as raised:
        orders.transition(order.id, actor="ops", target=target)
    assert raised.value.context["command"] == command
    assert raised.value.context["state"] == target.value


def test_a_job_without_an_invoice_cannot_be_closed(
    services: tuple[EquipmentService, WorkOrderService],
    billing: BillingService,
    unit_id: str,
) -> None:
    """The close rule reads the invoice; a job with none must not slip past it."""
    _, orders = services
    order = _drive_to(orders, billing, unit_id, WorkOrderState.DIAGNOSED)
    shop_orders = WorkOrderService(orders.database, orders.clock, orders.audit)
    invoiced = shop_orders._orders.get(order.id)
    from dataclasses import replace

    shop_orders._orders.save(replace(invoiced, state=WorkOrderState.INVOICED))
    with pytest.raises(RuleViolationError, match="this job has none"):
        shop_orders.transition(order.id, actor="ops", target=WorkOrderState.CLOSED)
