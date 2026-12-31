"""Quoting: pricing the work that was booked, and the customer's answer to it.

A quotation is a priced revision of the work recorded on a job. Issuing one moves the job
to "quoted"; accepting one is what lets the job be invoiced after release; a quotation
that lapses must be reissued rather than edited.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from cogwright.domain.base import Service
from cogwright.domain.corrections import next_step
from cogwright.domain.postings import posting_stamp
from cogwright.domain.pricing import price_work
from cogwright.specs.clock import Clock, day_of, from_iso, to_iso
from cogwright.specs.enums import QuotationState, WorkOrderState
from cogwright.specs.errors import ConflictError, MoneyError, RuleViolationError
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import QUOTATION_PREFIX, Quotation
from cogwright.store.audit import AuditTrail
from cogwright.store.billing import LabourLineRepository, PartLineRepository, QuotationRepository
from cogwright.store.customers import CustomerRepository
from cogwright.store.database import Database
from cogwright.store.invoicing import InvoiceRepository
from cogwright.store.workorders import SequenceRepository, WorkOrderRepository

QUOTATION_ENTITY = "quotation"

#: A quotation can be issued from diagnosis, or revised while it is outstanding.
#: Work can be re-quoted until the job is billed. More work gets booked after the
#: customer agreed the first price, and refusing the revision left that work with no
#: document that could ever bill it.
QUOTABLE_STATES = frozenset(
    {
        WorkOrderState.DIAGNOSED,
        WorkOrderState.QUOTED,
        WorkOrderState.APPROVED,
        WorkOrderState.IN_PROGRESS,
        WorkOrderState.AWAITING_PARTS,
        WorkOrderState.INSPECTION,
        WorkOrderState.RELEASED,
    }
)


class QuotingService(Service):
    """Prices booked work, issues revisions and records the customer's answer."""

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
        self._labour = LabourLineRepository(database)
        self._part_lines = PartLineRepository(database)
        self._quotations = QuotationRepository(database)
        self._sequences = SequenceRepository(database)

    def issue_quotation(
        self,
        work_order_id: str,
        *,
        actor: str,
        discount: Money | None = None,
        note: str = "",
    ) -> Quotation:
        """Price the booked work and issue it as a new revision."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._orders.get(work_order_id)
            if order.state not in QUOTABLE_STATES:
                raise RuleViolationError(
                    "a quotation is issued after diagnosis and before the bill. "
                    f"Run {next_step(self.database, order)}",
                    work_order_id=work_order_id,
                    state=order.state.value,
                )
            labour = self._labour.list_for(work_order_id)
            parts = self._part_lines.list_for(work_order_id)
            if not labour and not parts:
                raise RuleViolationError(
                    "nothing has been booked to quote yet. "
                    f"Run cogwright billing labour {order.number} --technician <name> "
                    "--class <class> --hours <hours> --on YYYY-MM-DD",
                    work_order_id=work_order_id,
                )
            original = InvoiceRepository(self.database).for_work_order(order.id)
            terms = self._quotations.get(original.quotation_id) if original else None
            tax_rate = (
                terms.tax_rate_basis_points if terms else self._tax_rate_for(order.customer_id)
            )
            if discount is None:
                discount = terms.discount if terms else Money.zero(order.currency)
            priced = price_work(
                currency=order.currency,
                labour_lines=labour,
                part_lines=parts,
                discount=discount,
                tax_rate_basis_points=tax_rate,
                warranty_outcome=order.warranty_outcome,
            )
            stamp = posting_stamp(self.database, self.clock)
            previous = self._quotations.open_for(work_order_id)
            if previous is not None and self._is_expired(previous):
                self._quotations.save(
                    replace(previous, state=QuotationState.EXPIRED, updated_at=stamp)
                )
            self._quotations.supersede(order.id, stamp, keep_accepted=True)
            revision = len(self._quotations.list_for(work_order_id)) + 1
            quotation = Quotation(
                id=new_id(QUOTATION_PREFIX),
                work_order_id=work_order_id,
                revision=revision,
                state=QuotationState.ISSUED,
                labour=priced.labour,
                parts=priced.parts,
                subtotal=priced.subtotal,
                discount=priced.discount,
                tax=priced.tax,
                total=priced.total,
                covered=priced.covered,
                tax_rate_basis_points=tax_rate,
                note=note,
                issued_at=stamp,
                expires_at=self._expiry(stamp),
                created_at=stamp,
                updated_at=stamp,
            )
            self._quotations.add(quotation)
            if order.state is WorkOrderState.DIAGNOSED:
                self._orders.save(replace(order, state=WorkOrderState.QUOTED, updated_at=stamp))
            self.record(
                actor=actor,
                action="quotation.issue",
                entity=QUOTATION_ENTITY,
                entity_id=quotation.id,
                payload={
                    "work_order": order.number,
                    "revision": revision,
                    "total": quotation.total.render(),
                    "covered": quotation.covered.render(),
                },
            )
        return quotation

    def accept_quotation(self, work_order_id: str, *, actor: str) -> Quotation:
        """Accept the open quotation, moving the job into approved work."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._orders.get(work_order_id)
            quotation = self._require_open_quotation(work_order_id)
            if self._is_expired(quotation):
                # A refused acceptance changes nothing: the transaction rolls back, so
                # the quotation stays open and a revision issued next marks it expired.
                raise RuleViolationError(
                    "that quotation has expired and must be reissued. "
                    f"Run cogwright billing quote {order.number}",
                    work_order_id=work_order_id,
                    expires_at=quotation.expires_at,
                )
            stamp = posting_stamp(self.database, self.clock)
            self._quotations.supersede(order.id, stamp, keep_id=quotation.id)
            accepted = self._quotations.save(
                replace(
                    quotation, state=QuotationState.ACCEPTED, accepted_at=stamp, updated_at=stamp
                )
            )
            if order.state is WorkOrderState.QUOTED:
                self._orders.save(replace(order, state=WorkOrderState.APPROVED, updated_at=stamp))
            self.record(
                actor=actor,
                action="quotation.accept",
                entity=QUOTATION_ENTITY,
                entity_id=quotation.id,
                payload={"work_order": order.number, "total": quotation.total.render()},
            )
        return accepted

    def decline_quotation(self, work_order_id: str, *, actor: str) -> Quotation:
        """Decline the open quotation and cancel the job."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            order = self._orders.get(work_order_id)
            quotation = self._require_open_quotation(work_order_id)
            stamp = posting_stamp(self.database, self.clock)
            declined = self._quotations.save(
                replace(quotation, state=QuotationState.DECLINED, updated_at=stamp)
            )
            self._orders.save(
                replace(
                    order,
                    state=WorkOrderState.CANCELLED,
                    closed_at=stamp,
                    updated_at=stamp,
                )
            )
            self.database.execute(
                "UPDATE quotations SET declined_at=? WHERE id=?", (stamp, quotation.id)
            )
            self.record(
                actor=actor,
                action="quotation.decline",
                entity=QUOTATION_ENTITY,
                entity_id=quotation.id,
                payload={"work_order": order.number},
            )
        return declined

    def quotations(self, work_order_id: str) -> list[Quotation]:
        return self._quotations.list_for(work_order_id)

    def _require_open_quotation(self, work_order_id: str) -> Quotation:
        quotation = self._quotations.open_for(work_order_id)
        if quotation is None:
            order = self._orders.get(work_order_id)
            raise ConflictError(
                f"the job has no open quotation. Run cogwright billing quote {order.number}",
                work_order_id=work_order_id,
            )
        return quotation

    def _tax_rate_for(self, customer_id: str) -> int:
        customer = self._customers.get(customer_id)
        return 0 if customer.tax_exempt else self.tax_rate_basis_points

    def _expiry(self, stamp: str) -> str:
        issued = from_iso(stamp)
        return to_iso(issued + timedelta(days=self.quote_valid_days))

    def _is_expired(self, quotation: Quotation) -> bool:
        """Whether the shop's day has moved past the day the offer was good until.

        A quotation is good for a number of days, so the last day is a whole day: comparing the
        two instants ended it at the hour it was raised, and refused an order placed that
        afternoon on a quotation the shop was still honouring.
        """
        if quotation.expires_at is None:
            return False
        zone = self.clock.zone
        return day_of(self.clock.now(), zone) > day_of(from_iso(quotation.expires_at), zone)


__all__ = ["QUOTABLE_STATES", "QuotingService"]
