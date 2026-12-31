"""Work order rules: one job per unit, a fixed state graph, and who pays.

The state graph is the spine of the shop. Every command that moves a job forward
asks this module first, and the module answers from one table, so the CLI cannot
invent a shortcut from "quoted" straight to "released". Three side effects hang off
the graph because they are not optional bookkeeping: opening a job takes the unit
into the shop, releasing it puts the unit back into service, and closing or
cancelling a job stamps the day it ended.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime

from cogwright.domain.base import Service
from cogwright.domain.corrections import next_step
from cogwright.domain.postings import posting_stamp
from cogwright.domain.unit_rules import refuse_a_scrapped_unit
from cogwright.specs.clock import Clock
from cogwright.specs.enums import (
    DefectCode,
    InvoiceState,
    Priority,
    Severity,
    UnitStatus,
    WarrantyOutcome,
    WorkOrderState,
)
from cogwright.specs.errors import ConflictError, RuleViolationError
from cogwright.specs.ids import new_id
from cogwright.specs.records.work import FINDING_PREFIX, WORK_ORDER_PREFIX, IntakeFinding, WorkOrder
from cogwright.store.audit import AuditTrail
from cogwright.store.customers import CustomerRepository
from cogwright.store.database import Database
from cogwright.store.equipment import EquipmentUnitRepository
from cogwright.store.invoicing import InvoiceRepository
from cogwright.store.quotations import QuotationRepository
from cogwright.store.sites import SiteRepository
from cogwright.store.tooling import ToolUseRepository
from cogwright.store.workorders import (
    IntakeFindingRepository,
    SequenceRepository,
    WorkOrderRepository,
)

ENTITY = "work_order"

#: Every legal move, in one place. A target that is not listed here does not exist.
ALLOWED_TRANSITIONS: dict[WorkOrderState, frozenset[WorkOrderState]] = {
    WorkOrderState.DRAFT: frozenset({WorkOrderState.INTAKE, WorkOrderState.CANCELLED}),
    WorkOrderState.INTAKE: frozenset({WorkOrderState.DIAGNOSED, WorkOrderState.CANCELLED}),
    WorkOrderState.DIAGNOSED: frozenset({WorkOrderState.QUOTED, WorkOrderState.CANCELLED}),
    WorkOrderState.QUOTED: frozenset({WorkOrderState.APPROVED, WorkOrderState.CANCELLED}),
    WorkOrderState.APPROVED: frozenset({WorkOrderState.IN_PROGRESS, WorkOrderState.CANCELLED}),
    WorkOrderState.IN_PROGRESS: frozenset(
        {WorkOrderState.AWAITING_PARTS, WorkOrderState.INSPECTION}
    ),
    WorkOrderState.AWAITING_PARTS: frozenset({WorkOrderState.IN_PROGRESS}),
    WorkOrderState.INSPECTION: frozenset({WorkOrderState.IN_PROGRESS, WorkOrderState.RELEASED}),
    WorkOrderState.RELEASED: frozenset({WorkOrderState.INVOICED, WorkOrderState.IN_PROGRESS}),
    WorkOrderState.INVOICED: frozenset({WorkOrderState.CLOSED}),
    WorkOrderState.CLOSED: frozenset(),
    WorkOrderState.CANCELLED: frozenset(),
    WorkOrderState.ON_HOLD: frozenset(),
}

#: The states a job can be parked from. Holding is an interruption, not a stage.
#: States a job reaches by being billed, with the command that takes it there. Moving a
#: job into one of these by hand would claim work was quoted, accepted or invoiced when
#: no document exists, which is the difference between a state and a fact.
DOCUMENTED_STATES: dict[WorkOrderState, str] = {
    WorkOrderState.QUOTED: "billing quote",
    WorkOrderState.APPROVED: "billing accept",
    WorkOrderState.INVOICED: "billing invoice",
}

HOLDABLE = frozenset(
    {
        WorkOrderState.INTAKE,
        WorkOrderState.DIAGNOSED,
        WorkOrderState.QUOTED,
        WorkOrderState.APPROVED,
        WorkOrderState.IN_PROGRESS,
        WorkOrderState.AWAITING_PARTS,
        WorkOrderState.INSPECTION,
    }
)

#: Findings may be added while the job is still being written up.
FINDING_STATES = frozenset({WorkOrderState.DRAFT, WorkOrderState.INTAKE, WorkOrderState.DIAGNOSED})


class WorkOrderService(Service):
    """Opens jobs, records findings, and moves jobs along the graph."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._orders = WorkOrderRepository(database)
        self._findings = IntakeFindingRepository(database)
        self._sequences = SequenceRepository(database)
        self._units = EquipmentUnitRepository(database)
        self._sites = SiteRepository(database)
        self._customers = CustomerRepository(database)
        self._tool_uses = ToolUseRepository(database)
        self._invoices = InvoiceRepository(database)

    # -- opening ----------------------------------------------------------
    def open(
        self,
        *,
        actor: str,
        unit_id: str,
        reported_fault: str = "",
        priority: Priority = Priority.NORMAL,
    ) -> WorkOrder:
        """Take a unit into the shop and open a job for it."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            unit = self._units.get(unit_id)
            refuse_a_scrapped_unit(status=unit.status.value, action="taken in", unit_id=unit_id)
            existing = self._orders.open_for_unit(unit_id)
            if existing is not None:
                raise ConflictError(
                    "that unit already has an open work order",
                    unit_id=unit_id,
                    work_order_id=existing.id,
                    number=existing.number,
                )
            site = self._sites.get(unit.site_id)
            customer = self._customers.get(site.customer_id)
            stamp = self.stamp()
            sequence = self._sequences.next("work_order")
            order = WorkOrder(
                id=new_id(WORK_ORDER_PREFIX),
                number=_format_number(self.clock.now(), sequence),
                customer_id=customer.id,
                site_id=site.id,
                unit_id=unit.id,
                state=WorkOrderState.DRAFT,
                priority=priority,
                warranty_outcome=self.warranty_outcome(unit.id),
                currency=customer.currency,
                reported_fault=reported_fault,
                opened_at=stamp,
                created_at=stamp,
                updated_at=stamp,
            )
            self._orders.add(order)
            if unit.status is not UnitStatus.IN_SHOP:
                self._units.save(replace(unit, status=UnitStatus.IN_SHOP, updated_at=stamp))
            self.record(
                actor=actor,
                action="work_order.open",
                entity=ENTITY,
                entity_id=order.id,
                payload={
                    "number": order.number,
                    "unit_id": unit.id,
                    "warranty": order.warranty_outcome.value,
                },
            )
        return order

    # -- intake -----------------------------------------------------------
    def record_finding(
        self,
        work_order_id: str,
        *,
        actor: str,
        defect_code: DefectCode,
        severity: Severity,
        description: str,
    ) -> tuple[WorkOrder, IntakeFinding]:
        """Record one defect, moving a draft job into intake on the first finding."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._orders.get(work_order_id)
            if order.state not in FINDING_STATES:
                raise RuleViolationError(
                    "findings are recorded before the job is quoted",
                    work_order_id=work_order_id,
                    state=order.state.value,
                )
            recorded = self._findings.list_for(order.id)
            if defect_code is DefectCode.NO_FAULT_FOUND and recorded:
                raise RuleViolationError(
                    "a job cannot report no fault found beside a fault it did find",
                    work_order_id=work_order_id,
                    findings=[finding.defect_code.value for finding in recorded],
                )
            if defect_code is not DefectCode.NO_FAULT_FOUND and any(
                finding.defect_code is DefectCode.NO_FAULT_FOUND for finding in recorded
            ):
                raise RuleViolationError(
                    "that job is already recorded as having no fault",
                    work_order_id=work_order_id,
                    defect_code=defect_code.value,
                )
            stamp = self.stamp()
            finding = IntakeFinding(
                id=new_id(FINDING_PREFIX),
                work_order_id=order.id,
                defect_code=defect_code,
                severity=severity,
                description=description,
                recorded_at=stamp,
                recorded_by=actor,
            )
            self._findings.add(finding)
            if order.state is WorkOrderState.DRAFT:
                order = self._orders.save(
                    replace(order, state=WorkOrderState.INTAKE, updated_at=stamp)
                )
            self.record(
                actor=actor,
                action="work_order.finding",
                entity=ENTITY,
                entity_id=order.id,
                payload={"defect_code": defect_code.value, "severity": severity.value},
            )
        return order, finding

    def findings(self, work_order_id: str) -> list[IntakeFinding]:
        return self._findings.list_for(work_order_id)

    def diagnose(self, work_order_id: str, *, actor: str) -> WorkOrder:
        """Close the diagnosis stage, which needs at least one recorded finding."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._orders.get(work_order_id)
            if order.state is not WorkOrderState.INTAKE:
                raise RuleViolationError(
                    "only a job in intake can be diagnosed",
                    work_order_id=work_order_id,
                    state=order.state.value,
                )
            if self._findings.count_for(work_order_id) == 0:
                raise RuleViolationError(
                    "a job cannot be diagnosed without a recorded finding",
                    work_order_id=work_order_id,
                )
            updated = self._orders.save(
                replace(order, state=WorkOrderState.DIAGNOSED, updated_at=self.stamp())
            )
            self.record(
                actor=actor,
                action="work_order.diagnose",
                entity=ENTITY,
                entity_id=work_order_id,
                payload={"findings": self._findings.count_for(work_order_id)},
            )
        return updated

    # -- movement ---------------------------------------------------------
    def transition(
        self, work_order_id: str, *, actor: str, target: WorkOrderState, reason: str = ""
    ) -> WorkOrder:
        """Move a job to another state, applying the side effects of that move."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._orders.get(work_order_id)
            if order.state is WorkOrderState.ON_HOLD:
                raise RuleViolationError(
                    f"a job on hold is resumed, not moved. Run {next_step(self.database, order)}",
                    work_order_id=work_order_id,
                )
            if target in DOCUMENTED_STATES:
                raise RuleViolationError(
                    "that state is reached by billing the job. "
                    f"Run cogwright {DOCUMENTED_STATES[target]} {order.number}",
                    work_order_id=work_order_id,
                    state=target.value,
                    command=DOCUMENTED_STATES[target],
                )
            allowed = ALLOWED_TRANSITIONS[order.state]
            if target not in allowed:
                raise RuleViolationError(
                    f"that state change is not allowed. Run {next_step(self.database, order)}",
                    work_order_id=work_order_id,
                    from_state=order.state.value,
                    to_state=target.value,
                    allowed=sorted(state.value for state in allowed),
                )
            reopening = (
                order.state is WorkOrderState.RELEASED and target is WorkOrderState.IN_PROGRESS
            )
            stamp = posting_stamp(self.database, self.clock) if reopening else self.stamp()
            if reopening:
                bill = self._invoices.for_work_order(order.id)
                if not bill or bill.state is not InvoiceState.VOID or not reason.strip():
                    raise RuleViolationError(
                        "Returning to work requires a void bill and a reason. "
                        f"Run {next_step(self.database, order)}"
                    )
                unit = self._units.get(order.unit_id)
                refuse_a_scrapped_unit(status=unit.status.value, action="taken in", unit_id=unit.id)
                self._units.save(replace(unit, status=UnitStatus.IN_SHOP, updated_at=stamp))
                QuotationRepository(self.database).supersede(order.id, stamp)
            if target is WorkOrderState.RELEASED:
                self._require_calibrated_instruments(order.id)
            if target is WorkOrderState.CLOSED:
                self._require_paid_invoice(order.id)
            updated = replace(order, state=target, updated_at=stamp)
            if target is WorkOrderState.CLOSED:
                updated = replace(updated, closed_at=stamp)
            if target is WorkOrderState.CANCELLED:
                updated = replace(updated, closed_at=stamp)
            self._orders.save(updated)
            if target in {WorkOrderState.RELEASED, WorkOrderState.CANCELLED}:
                self._release_unit(order.unit_id, stamp)
            self.record(
                actor=actor,
                action="work_order.transition",
                entity=ENTITY,
                entity_id=work_order_id,
                payload={
                    "from": order.state.value,
                    "to": target.value,
                    **({"reason": reason.strip()} if reopening else {}),
                },
            )
        return updated

    def _require_paid_invoice(self, work_order_id: str) -> None:
        """A job is closed when the money is in, not before.

        Closing a job with a balance outstanding hides the debt behind a finished file:
        the invoice stays open, but nobody looks at a job that is closed.
        """
        # A supplement and the original can both have a balance.
        open_number = self.database.scalar(
            """SELECT number FROM invoice_balances WHERE work_order_id=?
               AND state NOT IN ('void','draft') AND outstanding_minor>0
               ORDER BY issued_at,number LIMIT 1""",
            (work_order_id,),
        )
        invoice = (
            self._invoices.by_number(str(open_number))
            if open_number
            else self._invoices.for_work_order(work_order_id)
        )
        if invoice is None:
            raise RuleViolationError(
                "a job is closed against a paid invoice, and this job has none",
                work_order_id=work_order_id,
            )
        if not invoice.outstanding.is_zero:
            raise RuleViolationError(
                "a job cannot be closed while its invoice is unpaid. "
                f"Run cogwright billing pay {invoice.number} "
                f"--amount {invoice.outstanding.render()}",
                work_order_id=work_order_id,
                invoice=invoice.number,
                outstanding=invoice.outstanding.render(),
            )

    def hold(self, work_order_id: str, *, actor: str, reason: str) -> WorkOrder:
        """Park a job, remembering the state it will resume to."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._orders.get(work_order_id)
            if order.state not in HOLDABLE:
                raise RuleViolationError(
                    f"a job cannot be held from that state. Run {next_step(self.database, order)}",
                    work_order_id=work_order_id,
                    state=order.state.value,
                )
            updated = self._orders.save(
                replace(
                    order,
                    state=WorkOrderState.ON_HOLD,
                    held_from_state=order.state,
                    updated_at=self.stamp(),
                )
            )
            self.record(
                actor=actor,
                action="work_order.hold",
                entity=ENTITY,
                entity_id=work_order_id,
                payload={"from": order.state.value, "reason": reason.strip()},
            )
        return updated

    def resume(self, work_order_id: str, *, actor: str) -> WorkOrder:
        """Return a held job to the state it was parked from."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._orders.get(work_order_id)
            if order.state is not WorkOrderState.ON_HOLD or order.held_from_state is None:
                raise RuleViolationError(
                    "only a job on hold can be resumed",
                    work_order_id=work_order_id,
                    state=order.state.value,
                )
            updated = self._orders.save(
                replace(
                    order,
                    state=order.held_from_state,
                    held_from_state=None,
                    updated_at=self.stamp(),
                )
            )
            self.record(
                actor=actor,
                action="work_order.resume",
                entity=ENTITY,
                entity_id=work_order_id,
                payload={"to": updated.state.value},
            )
        return updated

    # -- reads ------------------------------------------------------------
    def get(self, work_order_id: str) -> WorkOrder:
        return self._orders.get(work_order_id)

    def by_number(self, number: str) -> WorkOrder:
        return self._orders.by_number(number)

    def list(
        self,
        *,
        state: WorkOrderState | None = None,
        customer_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[WorkOrder]:
        return self._orders.list(state=state, customer_id=customer_id, limit=limit, offset=offset)

    def for_unit(self, unit_id: str, *, limit: int = 100) -> Sequence[WorkOrder]:
        """Every job ever opened on one machine, newest first."""
        return self._orders.list_for_unit(unit_id, limit=limit)

    def count(self, *, state: WorkOrderState | None = None) -> int:
        return self._orders.count(state=state)

    # -- rules ------------------------------------------------------------
    def warranty_outcome(self, unit_id: str) -> WarrantyOutcome:
        """Whether the unit's warranty still covers work done today."""
        unit = self._units.get(unit_id)
        if unit.in_warranty_on(self.clock.now()):
            return WarrantyOutcome.IN_WARRANTY
        return WarrantyOutcome.OUT_OF_WARRANTY

    def _require_calibrated_instruments(self, work_order_id: str) -> None:
        """A job cannot be released on readings from an out-of-calibration instrument."""
        lapsed = self._tool_uses.uncalibrated_uses(work_order_id)
        if lapsed:
            raise RuleViolationError(
                "a job cannot be released when an instrument was out of calibration",
                work_order_id=work_order_id,
                instruments=[
                    {"serial": str(row["serial"]), "used_on": str(row["used_on"])} for row in lapsed
                ],
            )

    def _release_unit(self, unit_id: str, stamp: str) -> None:
        """Return a unit to service when its job ends."""
        unit = self._units.get(unit_id)
        if unit.status is UnitStatus.IN_SHOP:
            self._units.save(replace(unit, status=UnitStatus.IN_SERVICE, updated_at=stamp))


def _format_number(moment: datetime, sequence: int) -> str:
    return f"WO-{moment.year:04d}-{sequence:05d}"
