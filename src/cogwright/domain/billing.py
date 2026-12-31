"""Billing rules: booking work, quoting it, invoicing it, and taking the money.

The chain of custody for money in this shop is short and strict:

* hours and parts are booked against a job only while it is approved and in hand;
* a quotation is priced from exactly what was booked, and issuing it is what moves
  the job to "quoted";
* only an accepted, unexpired quotation can be invoiced, and only after the unit
  has been released;
* an invoice can be paid in parts but never beyond its total.

Every step records the amount it created, so a disputed invoice can be walked back
to the hours and parts that produced it.
"""

from __future__ import annotations

from datetime import datetime

from cogwright.domain.corrections import historical_part, historical_rate, next_step, work_day
from cogwright.domain.invoicing import InvoicingService
from cogwright.domain.postings import posting_stamp, require_open
from cogwright.domain.quoting import QuotingService
from cogwright.specs.clock import Clock
from cogwright.specs.enums import (
    InvoiceState,
    PaymentTerms,
    QuotationState,
    RateClass,
    WorkOrderState,
)
from cogwright.specs.errors import (
    MoneyError,
    NotFoundError,
    RuleViolationError,
    ValidationError,
)
from cogwright.specs.hours import Hours
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing import (
    LABOUR_PREFIX,
    PART_LINE_PREFIX,
    LabourLine,
    PartLine,
)
from cogwright.specs.records.billing_documents import (
    Quotation,
)
from cogwright.specs.records.work import WorkOrder
from cogwright.store.audit import AuditTrail
from cogwright.store.billing import (
    LabourLineRepository,
    PartLineRepository,
    QuotationRepository,
)
from cogwright.store.catalogue import LabourRateRepository, PartRepository
from cogwright.store.customers import CustomerRepository
from cogwright.store.database import Database
from cogwright.store.invoicing import InvoiceRepository
from cogwright.store.workorders import SequenceRepository, WorkOrderRepository

QUOTATION_ENTITY = "quotation"
INVOICE_ENTITY = "invoice"

#: Where work may be recorded.
#:
#: From diagnosis onwards, because a quotation is priced from the work recorded on
#: the job: the shop writes down the labour and parts it expects to use, quotes
#: that, and keeps recording as the repair actually proceeds. A revision is issued
#: whenever the recorded work changes enough to matter.
BILLABLE_STATES = frozenset(
    {
        WorkOrderState.DIAGNOSED,
        WorkOrderState.QUOTED,
        WorkOrderState.APPROVED,
        WorkOrderState.IN_PROGRESS,
        WorkOrderState.AWAITING_PARTS,
        WorkOrderState.INSPECTION,
    }
)

#: A quotation can be issued from diagnosis, or revised while it is outstanding.
QUOTABLE_STATES = frozenset({WorkOrderState.DIAGNOSED, WorkOrderState.QUOTED})

#: How many days a customer has to pay, per terms code.
TERM_DAYS: dict[PaymentTerms, int] = {
    PaymentTerms.DUE_ON_RECEIPT: 0,
    PaymentTerms.NET_15: 15,
    PaymentTerms.NET_30: 30,
    PaymentTerms.NET_45: 45,
    PaymentTerms.NET_60: 60,
}


class BillingService(InvoicingService):
    """Books labour and parts, prices them, and invoices the customer."""

    def __init__(
        self,
        database: Database,
        clock: Clock,
        audit: AuditTrail,
        *,
        tax_rate_basis_points: int = 0,
        quote_valid_days: int = 30,
    ) -> None:
        super().__init__(database, clock, audit)
        if tax_rate_basis_points < 0:
            raise MoneyError("the tax rate cannot be negative")
        if quote_valid_days < 1:
            raise MoneyError("a quotation must stay open for at least one day")
        self.tax_rate_basis_points = tax_rate_basis_points
        self.quote_valid_days = quote_valid_days
        self._orders = WorkOrderRepository(database)
        self._customers = CustomerRepository(database)
        self._parts = PartRepository(database)
        self._rates = LabourRateRepository(database)
        self._labour = LabourLineRepository(database)
        self._part_lines = PartLineRepository(database)
        self._quotations = QuotationRepository(database)
        self._quoting = QuotingService(
            database,
            clock,
            audit,
            tax_rate_basis_points=tax_rate_basis_points,
            quote_valid_days=quote_valid_days,
        )
        self._invoices = InvoiceRepository(database)
        self._sequences = SequenceRepository(database)

    # -- booking ----------------------------------------------------------
    def book_labour(
        self,
        work_order_id: str,
        *,
        actor: str,
        technician: str,
        rate_class: RateClass,
        hours: Hours,
        performed_on: str,
    ) -> LabourLine:
        """Book hours at the rate card, capturing the rate on the line."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._require_billable(work_order_id)
            # The rate card is keyed by class and currency, so a job is charged at the rate
            # the shop set in the job's own currency, or it is charged at no rate at all.
            try:
                rate = self._rates.get(rate_class, order.currency)
            except NotFoundError as missing:
                raise RuleViolationError(
                    "no hourly rate is set for that labour class in the job's currency",
                    rate_class=rate_class.value,
                    currency=order.currency,
                ) from missing
            day = work_day(performed_on, self.clock)
            stamp = posting_stamp(self.database, self.clock)
            correcting = self._correcting(order)
            if not correcting:
                require_open(self.database, day)
            hourly = (
                historical_rate(self.database, self.clock, order, day, rate_class)
                if correcting and day < self.clock.today()
                else rate.hourly_rate
            )
            line = LabourLine(
                id=new_id(LABOUR_PREFIX),
                work_order_id=order.id,
                technician=technician,
                rate_class=rate_class,
                hours=hours,
                rate=hourly,
                performed_on=day.isoformat(),
                recorded_at=stamp,
            )
            self._labour.add(line)
            self.record(
                actor=actor,
                action="labour.book",
                entity="work_order",
                entity_id=order.id,
                payload={
                    "line_id": line.id,
                    "performed_on": line.performed_on,
                    "correction": correcting,
                    "technician": line.technician,
                    "rate_class": rate_class.value,
                    "hours": line.hours.render(),
                    "rate": line.rate.render(),
                    "amount": line.amount.render(),
                },
            )
        return line

    def fit_part(
        self,
        work_order_id: str,
        *,
        actor: str,
        sku: str,
        quantity: int,
        performed_on: str | None = None,
        note: str = "",
    ) -> PartLine:
        """Take a part off the shelf onto the job, capturing its price and cost."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._require_billable(work_order_id)
            part = self._parts.by_sku(sku)
            if not part.is_active:
                raise RuleViolationError(
                    "that part is not active; use its replacement",
                    sku=part.sku,
                    superseded_by=part.superseded_by,
                )
            if part.currency != order.currency:
                raise MoneyError(
                    "the part is priced in a different currency than the job",
                    job=order.currency,
                    part=part.currency,
                )
            if part.stock_on_hand < quantity:
                raise RuleViolationError(
                    "not enough stock on the shelf",
                    sku=part.sku,
                    requested=quantity,
                    stock_on_hand=part.stock_on_hand,
                )
            day = self.clock.today() if performed_on is None else work_day(performed_on, self.clock)
            price, cost = part.unit_price, part.unit_cost
            if day < self.clock.today():
                if not self._correcting(order):
                    raise RuleViolationError(
                        "Earlier part dates require a void. "
                        f"Run cogwright billing lines {order.number}"
                    )
                price, cost = historical_part(self.database, self.clock, order, day, part)
            line = PartLine(
                id=new_id(PART_LINE_PREFIX),
                work_order_id=order.id,
                part_id=part.id,
                quantity=quantity,
                unit_price=price,
                unit_cost=cost,
                note=note,
                recorded_at=posting_stamp(self.database, self.clock),
            )
            self._part_lines.add(line)
            self._parts.adjust_stock(part.id, -quantity, updated_at=self.stamp())
            self.record(
                actor=actor,
                action="part.fit",
                entity="work_order",
                entity_id=order.id,
                payload={
                    "line_id": line.id,
                    "performed_on": str(day),
                    "sku": part.sku,
                    "quantity": quantity,
                    "stock_after": part.stock_on_hand - quantity,
                    "amount": line.amount.render(),
                },
            )
        return line

    def unfit_part(
        self,
        work_order_id: str,
        *,
        actor: str,
        line_id: str,
        reason: str,
        quantity: int | None = None,
    ) -> PartLine | None:
        """Take a part back off a job and put it on the shelf again.

        The wrong part gets fitted, and today the only way back is a correction nobody
        records. Un-fitting is refused once the customer has accepted the price: at that
        point the part is a line the customer agreed to pay for, and the answer is a new
        quotation revision, not a quiet change behind the accepted one.
        """
        actor = self.require_actor(actor)
        reason = (reason or "").strip()
        if not reason:
            raise ValidationError("un-fitting a part needs a reason")
        with self.database.transaction():
            order = self._require_billable(work_order_id)
            self._require_unaccepted(order)
            line = self._part_lines.get(line_id)
            if line.work_order_id != order.id:
                raise RuleViolationError(
                    "that part line belongs to another job",
                    line_id=line_id,
                    work_order_id=order.id,
                )
            take = line.quantity if quantity is None else quantity
            if take < 1 or take > line.quantity:
                raise ValidationError(
                    "the quantity taken back must be between one and what was fitted",
                    fitted=line.quantity,
                    taken_back=take,
                )
            part = self._parts.get(line.part_id)
            remaining = line.quantity - take
            stamp = posting_stamp(self.database, self.clock)
            self.database.execute(
                """INSERT INTO booking_returns
                   (work_order_id,line_id,returned_at,booked_on,part_id,quantity,
                    unit_price_minor,unit_cost_minor)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    order.id,
                    line.id,
                    stamp,
                    line.recorded_at,
                    line.part_id,
                    take,
                    line.unit_price.minor,
                    line.unit_cost.minor,
                ),
            )
            self._parts.adjust_stock(part.id, take, updated_at=stamp)
            if remaining == 0:
                self._part_lines.delete(line.id)
            else:
                self._part_lines.save(
                    PartLine(
                        id=line.id,
                        work_order_id=line.work_order_id,
                        part_id=line.part_id,
                        quantity=remaining,
                        unit_price=line.unit_price,
                        unit_cost=line.unit_cost,
                        note=line.note,
                        recorded_at=line.recorded_at,
                    )
                )
            self.record(
                actor=actor,
                action="part.unfit",
                entity="work_order",
                entity_id=order.id,
                payload={
                    "sku": part.sku,
                    "quantity": take,
                    "reason": reason,
                    "stock_after": part.stock_on_hand + take,
                },
            )
        return None if remaining == 0 else self._part_lines.get(line.id)

    def unbook_labour(
        self, work_order_id: str, *, actor: str, line_id: str, reason: str
    ) -> LabourLine:
        """Take wrongly booked hours off a job, recording why.

        Hours booked against the wrong job, or for a technician who was not there, are
        the most common correction in a shop, and the only fix used to be a second
        booking that cancelled the first and explained nothing.
        """
        actor = self.require_actor(actor)
        reason = (reason or "").strip()
        if not reason:
            raise ValidationError("un-booking hours needs a reason")
        with self.database.transaction():
            order = self._require_billable(work_order_id)
            self._require_unaccepted(order)
            line = self._labour.get(line_id)
            if line.work_order_id != order.id:
                raise RuleViolationError(
                    "that labour line belongs to another job",
                    line_id=line_id,
                    work_order_id=order.id,
                )
            stamp = posting_stamp(self.database, self.clock)
            self.database.execute(
                """INSERT INTO booking_returns
                   (work_order_id,line_id,returned_at,booked_on,recorded_at,technician,rate_class,
                    hours_hundredths,rate_minor)
                   SELECT work_order_id,id,?,performed_on,recorded_at,technician,rate_class,
                          hours_hundredths,rate_minor FROM work_order_labour WHERE id = ?""",
                (stamp, line.id),
            )
            self._labour.delete(line.id)
            self.record(
                actor=actor,
                action="labour.unbook",
                entity="work_order",
                entity_id=order.id,
                payload={
                    "technician": line.technician,
                    "hours": line.hours.render(),
                    "amount": line.amount.render(),
                    "reason": reason,
                },
            )
        return line

    def labour_lines(self, work_order_id: str) -> list[LabourLine]:
        return self._labour.list_for(work_order_id)

    def part_lines(self, work_order_id: str) -> list[PartLine]:
        return self._part_lines.list_for(work_order_id)

    # -- quotation --------------------------------------------------------
    # -- quoting, delegated ----------------------------------------------
    def issue_quotation(
        self,
        work_order_id: str,
        *,
        actor: str,
        discount: Money | None = None,
        note: str = "",
    ) -> Quotation:
        """Price the booked work and issue it as a new revision."""
        return self._quoting.issue_quotation(
            work_order_id, actor=actor, discount=discount, note=note
        )

    def accept_quotation(self, work_order_id: str, *, actor: str) -> Quotation:
        """Record the customer's acceptance of the open quotation."""
        return self._quoting.accept_quotation(work_order_id, actor=actor)

    def decline_quotation(self, work_order_id: str, *, actor: str) -> Quotation:
        """Record the customer's refusal of the open quotation."""
        return self._quoting.decline_quotation(work_order_id, actor=actor)

    def quotations(self, work_order_id: str) -> list[Quotation]:
        """Every revision issued for a job, oldest first."""
        return self._quoting.quotations(work_order_id)

    # -- invoicing --------------------------------------------------------
    # -- invoicing, delegated ---------------------------------------------

    def _correcting(self, order: WorkOrder) -> bool:
        last = self._invoices.for_work_order(order.id)
        return last is not None and last.state is InvoiceState.VOID

    def _require_unaccepted(self, order: WorkOrder) -> None:
        quote = self._quotations.latest(order.id)
        if quote and quote.state is QuotationState.ACCEPTED:
            raise RuleViolationError(
                f"the customer has accepted the price. Run cogwright billing quote {order.number}",
                work_order_id=order.id,
                revision=quote.revision,
            )

    def _require_billable(self, work_order_id: str) -> WorkOrder:
        order = self._orders.get(work_order_id)
        if order.state not in BILLABLE_STATES:
            raise RuleViolationError(
                f"work is recorded from diagnosis onwards. Run {next_step(self.database, order)}",
                work_order_id=work_order_id,
                state=order.state.value,
                allowed=sorted(state.value for state in BILLABLE_STATES),
            )
        # A change after a correction quote requires another revision, even with a frozen clock.
        if self._correcting(order):
            self._quotations.supersede(order.id, self.stamp())
        return order


def _invoice_number(moment: datetime, sequence: int) -> str:
    return f"INV-{moment.year:04d}-{sequence:05d}"


__all__ = [
    "BILLABLE_STATES",
    "QUOTABLE_STATES",
    "TERM_DAYS",
    "BillingService",
]
