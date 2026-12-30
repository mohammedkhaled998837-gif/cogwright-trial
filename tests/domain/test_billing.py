"""Billing rules: book, quote, accept, invoice, pay, and the refusals in between."""

from __future__ import annotations

from datetime import timedelta

import pytest
from tests.workshop import Workshop

from cogwright.domain.billing import BillingService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import (
    InvoiceState,
    PartClass,
    QuotationState,
    RateClass,
    WorkOrderState,
)
from cogwright.specs.errors import ConflictError, MoneyError, RuleViolationError
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_the_payment_preview_shows_what_the_payment_does(shop: Workshop) -> None:
    """The preview and the payment share one rule, so the figures cannot disagree."""
    order_id = shop.released()
    invoice = shop.billing.invoice(order_id, actor="ops")
    preview = shop.billing.preview_payment(invoice.number, amount=Money(3000, "USD"))
    paid = shop.billing.pay(invoice.number, actor="ops", amount=Money(3000, "USD"))

    assert preview.outstanding_after == paid.outstanding
    assert preview.recovered == Money.zero("USD")


def test_the_preview_promises_exactly_what_the_invoice_writes(shop: Workshop) -> None:
    """The preview and the write go through one rule, so the figures cannot drift apart."""
    order_id = shop.released()
    preview = shop.billing.invoice_preview(order_id)
    invoice = shop.billing.invoice(order_id, actor="ops")

    assert preview.subtotal == invoice.subtotal
    assert preview.tax == invoice.tax
    assert preview.total == invoice.total
    assert preview.work_order_id == invoice.work_order_id


def test_booking_labour_uses_the_rate_card(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    line = shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech.ahmed",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1.5"),
        performed_on="2026-03-03",
    )
    assert line.rate == Money(4500)
    assert line.amount == Money(6750)
    assert shop.billing.labour_lines(order_id) == [line]


def test_booking_labour_before_diagnosis_is_refused(shop: Workshop) -> None:
    order = shop.orders.open(actor="ops", unit_id=shop.unit.id)
    with pytest.raises(RuleViolationError, match="from diagnosis onwards"):
        shop.billing.book_labour(
            order.id,
            actor="tech",
            technician="tech",
            rate_class=RateClass.STANDARD,
            hours=Hours.parse("1"),
            performed_on="2026-03-03",
        )


def test_fitting_a_part_takes_it_off_the_shelf(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    line = shop.billing.fit_part(order_id, actor="tech", sku="BRG-6205", quantity=2)
    assert line.amount == Money(4200)
    assert shop.catalogue.part_by_sku("BRG-6205").stock_on_hand == 8


def test_fitting_more_than_the_shelf_holds_is_refused(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    with pytest.raises(RuleViolationError, match="not enough stock") as raised:
        shop.billing.fit_part(order_id, actor="tech", sku="BRG-6205", quantity=11)
    assert raised.value.context["stock_on_hand"] == 10


def test_an_inactive_part_cannot_be_fitted(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    shop.catalogue.register_part(
        actor="store",
        sku="BRG-6205-2RS",
        name="Sealed bearing",
        part_class=PartClass.BEARING,
        unit_cost=Money(1350),
        unit_price=Money(2300),
        stock_on_hand=5,
    )
    shop.catalogue.supersede(actor="buyer", old_sku="BRG-6205", new_sku="BRG-6205-2RS")
    with pytest.raises(RuleViolationError, match="not active"):
        shop.billing.fit_part(order_id, actor="tech", sku="BRG-6205", quantity=1)


def test_a_quotation_prices_the_booked_work(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1.5"),
        performed_on="2026-03-03",
    )
    shop.billing.fit_part(order_id, actor="tech", sku="BRG-6205", quantity=2)
    quotation = shop.billing.issue_quotation(order_id, actor="ops")
    assert quotation.labour == Money(6750)
    assert quotation.parts == Money(4200)
    assert quotation.subtotal == Money(10950)
    assert quotation.tax == Money(1588)  # 109.50 x 14.5% = 15.8775 -> 15.88
    assert quotation.total == Money(12538)
    assert quotation.state is QuotationState.ISSUED
    assert quotation.expires_at is not None
    assert shop.orders.get(order_id).state is WorkOrderState.QUOTED


def test_a_quotation_needs_booked_work(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    with pytest.raises(RuleViolationError, match="nothing has been booked"):
        shop.billing.issue_quotation(order_id, actor="ops")


def test_a_revision_supersedes_the_previous_one(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    first = shop.billing.issue_quotation(order_id, actor="ops")
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("2"),
        performed_on="2026-03-04",
    )
    second = shop.billing.issue_quotation(order_id, actor="ops")
    revisions = shop.billing.quotations(order_id)
    assert [q.revision for q in revisions] == [1, 2]
    assert revisions[0].state is QuotationState.SUPERSEDED
    assert second.total > first.total


def test_accepting_a_quotation_approves_the_work(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    quotation = shop.billing.issue_quotation(order_id, actor="ops")
    accepted = shop.billing.accept_quotation(order_id, actor="ops")
    assert accepted.state is QuotationState.ACCEPTED
    assert accepted.accepted_at is not None
    assert shop.orders.get(order_id).state is WorkOrderState.APPROVED
    assert quotation.id == accepted.id


def test_an_expired_quotation_must_be_reissued(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    shop.billing.issue_quotation(order_id, actor="ops")
    later = FixedClock(shop.clock.now() + timedelta(days=45))
    expired_service = BillingService(
        shop.database, later, shop.orders.audit, tax_rate_basis_points=1450
    )
    with pytest.raises(RuleViolationError, match="expired") as raised:
        expired_service.accept_quotation(order_id, actor="ops")
    assert raised.value.context["expires_at"] is not None
    # A refused acceptance leaves nothing behind; the next revision retires the old one.
    assert shop.billing.quotations(order_id)[0].state is QuotationState.ISSUED
    reissued = expired_service.issue_quotation(order_id, actor="ops")
    assert reissued.revision == 2
    assert shop.billing.quotations(order_id)[0].state is QuotationState.EXPIRED


def test_declining_a_quotation_cancels_the_job(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    shop.billing.issue_quotation(order_id, actor="ops")
    declined = shop.billing.decline_quotation(order_id, actor="ops")
    assert declined.state is QuotationState.DECLINED
    assert shop.orders.get(order_id).state is WorkOrderState.CANCELLED


def test_accepting_without_a_quotation_is_a_conflict(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    with pytest.raises(ConflictError, match="no open quotation"):
        shop.billing.accept_quotation(order_id, actor="ops")


def test_invoicing_needs_the_unit_released(shop: Workshop) -> None:
    order_id = shop.approved()
    with pytest.raises(RuleViolationError, match="release of the unit"):
        shop.billing.invoice(order_id, actor="ops")


def test_invoicing_bills_the_accepted_quotation(shop: Workshop) -> None:
    order_id = shop.released()
    invoice = shop.billing.invoice(order_id, actor="ops")
    assert invoice.number == "INV-2026-00001"
    assert invoice.total == Money(12538)
    assert invoice.subtotal == Money(10950)
    assert invoice.due_at == "2026-04-03T05:06:07.890Z"
    assert invoice.state is InvoiceState.ISSUED
    assert shop.orders.get(order_id).state is WorkOrderState.INVOICED
    assert shop.billing.invoice_for(order_id) == invoice


def test_payments_move_an_invoice_to_paid(shop: Workshop) -> None:
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    part = shop.billing.pay("INV-2026-00001", actor="accounts", amount=Money(5000))
    assert part.state is InvoiceState.PART_PAID
    assert part.outstanding == Money(7538)
    paid = shop.billing.pay("INV-2026-00001", actor="accounts", amount=Money(7538))
    assert paid.state is InvoiceState.PAID
    assert paid.outstanding == Money(0)


def test_a_payment_beyond_the_balance_is_refused(shop: Workshop) -> None:
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    with pytest.raises(RuleViolationError, match="larger than the outstanding balance"):
        shop.billing.pay("INV-2026-00001", actor="accounts", amount=Money(20000))


def test_a_payment_in_another_currency_is_refused(shop: Workshop) -> None:
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    with pytest.raises(MoneyError, match="invoice currency"):
        shop.billing.pay("INV-2026-00001", actor="accounts", amount=Money(100, "EUR"))


def test_a_zero_payment_is_refused(shop: Workshop) -> None:
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    with pytest.raises(MoneyError, match="positive amount"):
        shop.billing.pay("INV-2026-00001", actor="accounts", amount=Money(0))


def test_voiding_needs_an_unpaid_invoice(shop: Workshop) -> None:
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    shop.billing.pay("INV-2026-00001", actor="accounts", amount=Money(1000))
    with pytest.raises(RuleViolationError, match="credit it instead"):
        shop.billing.void("INV-2026-00001", actor="accounts")


def test_an_unpaid_invoice_can_be_voided(shop: Workshop) -> None:
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    voided = shop.billing.void("INV-2026-00001", actor="accounts")
    assert voided.state is InvoiceState.VOID
    assert shop.billing.invoices(state=InvoiceState.VOID) == [voided]


def test_the_service_refuses_an_impossible_configuration(
    database: Database, clock: FixedClock, audit: AuditTrail
) -> None:
    with pytest.raises(MoneyError, match="cannot be negative"):
        BillingService(database, clock, audit, tax_rate_basis_points=-1)
    with pytest.raises(MoneyError, match="at least one day"):
        BillingService(database, clock, audit, quote_valid_days=0)


def test_a_rate_in_another_currency_does_not_pay_for_a_job(shop: Workshop) -> None:
    """A rate set in euros is not a rate for a job priced in dollars."""
    order_id = shop.diagnosed()
    shop.catalogue.set_rate(
        actor="manager", rate_class=RateClass.FIELD, hourly_rate=Money(6000, "EUR")
    )
    with pytest.raises(RuleViolationError, match="in the job's currency"):
        shop.billing.book_labour(
            order_id,
            actor="tech",
            technician="tech",
            rate_class=RateClass.FIELD,
            hours=Hours.parse("1"),
            performed_on="2026-03-03",
        )


def test_a_part_in_another_currency_is_refused(shop: Workshop) -> None:
    order_id = shop.diagnosed()
    shop.catalogue.register_part(
        actor="store",
        sku="SEAL-EUR",
        name="Seal",
        part_class=PartClass.SEAL,
        unit_cost=Money(300, "EUR"),
        unit_price=Money(750, "EUR"),
        stock_on_hand=3,
    )
    with pytest.raises(MoneyError, match="different currency than the job"):
        shop.billing.fit_part(order_id, actor="tech", sku="SEAL-EUR", quantity=1)


def test_a_quotation_cannot_be_issued_before_diagnosis(shop: Workshop) -> None:
    order = shop.orders.open(actor="ops", unit_id=shop.unit.id)
    with pytest.raises(RuleViolationError, match="after diagnosis"):
        shop.billing.issue_quotation(order.id, actor="ops")


def test_a_void_invoice_takes_no_payment(shop: Workshop) -> None:
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    shop.billing.void("INV-2026-00001", actor="accounts")
    with pytest.raises(RuleViolationError, match="cannot take a payment"):
        shop.billing.pay("INV-2026-00001", actor="accounts", amount=Money(100))


def test_a_tax_exempt_customer_is_charged_no_tax(
    shop: Workshop, capsys: pytest.CaptureFixture[str]
) -> None:
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    order = shop.orders.get(order_id)
    shop.customers.update(order.customer_id, actor="ops", tax_exempt=True)
    quotation = shop.billing.issue_quotation(order_id, actor="ops")
    assert quotation.tax == Money(0)
    assert quotation.total == Money(4500)
