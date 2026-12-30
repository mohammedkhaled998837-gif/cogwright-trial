"""A workshop fixture shared by the domain tests.

It builds its data through the real services, so every test starts from a state the
application itself could have produced.
"""

from __future__ import annotations

from cogwright.domain.billing import BillingService
from cogwright.domain.catalogue import CatalogueService
from cogwright.domain.customers import CustomerService
from cogwright.domain.equipment import EquipmentService
from cogwright.domain.sites import SiteService
from cogwright.domain.workorders import WorkOrderService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import (
    DefectCode,
    PartClass,
    RateClass,
    Severity,
    WorkOrderState,
)
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


class Workshop:
    """A job in a known state, built through the real services."""

    def __init__(self, database: Database, clock: FixedClock, audit: AuditTrail) -> None:
        self.database = database
        self.clock = clock
        self.customers = CustomerService(database, clock, audit)
        self.sites = SiteService(database, clock, audit)
        self.equipment = EquipmentService(database, clock, audit)
        self.orders = WorkOrderService(database, clock, audit)
        self.catalogue = CatalogueService(database, clock, audit)
        self.billing = BillingService(database, clock, audit, tax_rate_basis_points=1450)
        customer = self.customers.create(
            actor="ops", code="ACME", name="Acme Water", currency="USD"
        )
        site = self.sites.create(
            actor="ops", customer_id=customer.id, code="MAIN", name="Main", country="EG"
        )
        model = self.equipment.register_model(
            actor="ops",
            manufacturer="Grundfos",
            model_code="NK-65",
            service_interval=Hours.parse("4000"),
        )
        self.unit = self.equipment.register_unit(
            actor="ops",
            model_id=model.id,
            site_id=site.id,
            serial_number="SN-1",
            commissioned_at="2023-01-01T00:00:00.000Z",
            warranty_months=12,
        )
        self.catalogue.set_rate(
            actor="manager", rate_class=RateClass.STANDARD, hourly_rate=Money(4500)
        )
        self.part = self.catalogue.register_part(
            actor="store",
            sku="BRG-6205",
            name="Ball bearing 6205",
            part_class=PartClass.BEARING,
            unit_cost=Money(1250),
            unit_price=Money(2100),
            stock_on_hand=10,
            reorder_point=4,
        )

    def diagnosed(self) -> str:
        order = self.orders.open(actor="ops", unit_id=self.unit.id, reported_fault="noisy")
        self.orders.record_finding(
            order.id,
            actor="tech",
            defect_code=DefectCode.BEARING_WEAR,
            severity=Severity.MAJOR,
            description="drive end bearing rough",
        )
        self.orders.diagnose(order.id, actor="ops")
        return order.id

    def approved(self) -> str:
        order_id = self.diagnosed()
        self.billing.book_labour(
            order_id,
            actor="tech",
            technician="tech.ahmed",
            rate_class=RateClass.STANDARD,
            hours=Hours.parse("1.5"),
            performed_on="2026-03-03",
        )
        self.billing.fit_part(order_id, actor="tech", sku="BRG-6205", quantity=2)
        self.billing.issue_quotation(order_id, actor="ops")
        self.billing.accept_quotation(order_id, actor="ops")
        return order_id

    def first_defect(self) -> DefectCode:
        return DefectCode.CORROSION

    def severity(self) -> Severity:
        return Severity.MINOR

    def rate_class(self) -> RateClass:
        return RateClass.STANDARD

    def one_hour(self) -> Hours:
        return Hours.parse("1")

    def released(self) -> str:
        order_id = self.approved()
        self.orders.transition(order_id, actor="ops", target=WorkOrderState.IN_PROGRESS)
        self.orders.transition(order_id, actor="ops", target=WorkOrderState.INSPECTION)
        self.orders.transition(order_id, actor="ops", target=WorkOrderState.RELEASED)
        return order_id
