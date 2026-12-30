"""The money flow has no dead ends: work booked late can be billed, and a void frees the job."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.billing import BillingService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import InvoiceState, WorkOrderState
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def test_work_booked_after_the_customer_agreed_is_billed_by_a_new_revision(
    shop: Workshop,
) -> None:
    """The error said "issue a new quotation"; now a revision is possible and it bills."""
    order_id = shop.approved()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech.sara",
        rate_class=shop.rate_class(),
        hours=Hours.parse("2"),
        performed_on="2026-03-04",
    )
    revision = shop.billing.issue_quotation(order_id, actor="ops")
    assert revision.revision == 2
    assert revision.subtotal == Money(19950)
    shop.billing.accept_quotation(order_id, actor="ops")
    for state in (WorkOrderState.IN_PROGRESS, WorkOrderState.INSPECTION, WorkOrderState.RELEASED):
        shop.orders.transition(order_id, actor="ops", target=state)
    invoice = shop.billing.invoice(order_id, actor="ops")
    assert invoice.total == revision.total


def test_an_accepted_revision_is_superseded_not_lost(shop: Workshop) -> None:
    order_id = shop.approved()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech.sara",
        rate_class=shop.rate_class(),
        hours=Hours.parse("1"),
        performed_on="2026-03-04",
    )
    shop.billing.issue_quotation(order_id, actor="ops")
    revisions = shop.billing.quotations(order_id)
    assert [(quotation.revision, quotation.state.value) for quotation in revisions] == [
        (1, "accepted"),
        (2, "issued"),
    ]


def test_a_void_invoice_puts_the_job_back_where_it_can_be_billed(shop: Workshop) -> None:
    order_id = shop.released()
    first = shop.billing.invoice(order_id, actor="ops")
    shop.billing.void(first.number, actor="ops")
    assert shop.orders.get(order_id).state is WorkOrderState.RELEASED
    second = shop.billing.invoice(order_id, actor="ops")
    assert second.number == "INV-2026-00002"
    assert second.state is InvoiceState.ISSUED


def test_the_replacement_invoice_is_the_one_the_close_rule_reads(shop: Workshop) -> None:
    order_id = shop.released()
    first = shop.billing.invoice(order_id, actor="ops")
    shop.billing.void(first.number, actor="ops")
    second = shop.billing.invoice(order_id, actor="ops")
    shop.billing.pay(second.number, actor="ops", amount=second.total)
    closed = shop.orders.transition(order_id, actor="ops", target=WorkOrderState.CLOSED)
    assert closed.state is WorkOrderState.CLOSED


def test_a_voided_invoice_that_was_paid_is_refused_before_the_job_moves(shop: Workshop) -> None:
    from cogwright.specs.errors import RuleViolationError

    order_id = shop.released()
    invoice = shop.billing.invoice(order_id, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=Money.parse("10.00", "USD"))
    with pytest.raises(RuleViolationError, match="cannot be voided"):
        shop.billing.void(invoice.number, actor="ops")
    assert shop.orders.get(order_id).state is WorkOrderState.INVOICED


def test_an_expired_quotation_is_superseded_not_expired_by_hand(shop: Workshop) -> None:
    """A revision issued after the old one lapsed is marked expired, not superseded."""
    from datetime import timedelta

    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech.ahmed",
        rate_class=shop.rate_class(),
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    shop.billing.issue_quotation(order_id, actor="ops")
    later = FixedClock(shop.clock.now() + timedelta(days=90))
    quoting = BillingService(
        shop.database, later, AuditTrail(shop.database, later), tax_rate_basis_points=1450
    )
    revision = quoting.issue_quotation(order_id, actor="ops")
    assert revision.revision == 2
    assert [q.state.value for q in quoting.quotations(order_id)] == ["expired", "issued"]


def test_an_invoice_listing_refuses_an_impossible_limit(shop: Workshop) -> None:
    from cogwright.specs.errors import ValidationError

    with pytest.raises(ValidationError, match="limit must be between"):
        shop.billing.invoices(limit=0)
