"""Money across features: one scenario, and every surface has to agree on the number.

The bugs this file exists to catch are the ones a single-feature test cannot see: a
credit note that the credit limit forgets, a refund the ageing report ignores, a void
invoice still sitting on the collections board. Each test builds the whole situation and
then asks every reader the same question.
"""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.collections import CollectionsService
from cogwright.domain.receipts import ReceiptService
from cogwright.domain.reports import ReportService
from cogwright.domain.statements import StatementService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import WorkOrderState
from cogwright.specs.errors import RuleViolationError
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database
from cogwright.store.invoicing import InvoiceRepository


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def _bill(shop: Workshop, serial: str = "SN-1") -> str:
    """A whole job on a unit, billed, returning the invoice number."""
    if serial == "SN-1":
        order_id = shop.released()
    else:
        unit = shop.equipment.register_unit(
            actor="ops",
            model_id=shop.unit.model_id,
            site_id=shop.unit.site_id,
            serial_number=serial,
            commissioned_at="2023-01-01T00:00:00.000Z",
            warranty_months=12,
        )
        order = shop.orders.open(actor="ops", unit_id=unit.id, reported_fault="noisy")
        shop.orders.record_finding(
            order.id,
            actor="tech",
            defect_code=shop.first_defect(),
            severity=shop.severity(),
            description="drive end bearing rough",
        )
        shop.orders.diagnose(order.id, actor="ops")
        shop.billing.book_labour(
            order.id,
            actor="tech",
            technician="tech.ahmed",
            rate_class=shop.rate_class(),
            hours=shop.one_hour(),
            performed_on="2026-03-03",
        )
        shop.billing.issue_quotation(order.id, actor="ops")
        shop.billing.accept_quotation(order.id, actor="ops")
        for state in (
            WorkOrderState.IN_PROGRESS,
            WorkOrderState.INSPECTION,
            WorkOrderState.RELEASED,
        ):
            shop.orders.transition(order.id, actor="ops", target=state)
        order_id = order.id
    return shop.billing.invoice(order_id, actor="ops").number


def _every_surface(shop: Workshop, days: int = 0) -> dict[str, int]:
    """What each reader says is owed, in minor units."""
    clock = FixedClock(shop.clock.now().replace(microsecond=0)) if days else shop.clock
    trail = AuditTrail(shop.database, clock)
    customer_id = shop.customers.by_code("ACME").id
    return {
        "statement": StatementService(shop.database, clock, trail)
        .statement(customer_id)
        .outstanding.minor,
        "receivables": sum(
            row.outstanding.minor
            for row in ReportService(shop.database, clock, "USD").receivables()
        ),
        "board": sum(
            row.outstanding.minor for row in CollectionsService(shop.database, clock, trail).board()
        ),
        "credit_limit": InvoiceRepository(shop.database).open_balance(customer_id),
    }


def test_a_credit_note_comes_off_every_surface(shop: Workshop) -> None:
    number = _bill(shop)
    shop.billing.credit(
        number, actor="manager", amount=Money.parse("25.38", "USD"), reason="wrong part"
    )
    owed = _every_surface(shop)
    assert owed == {
        "statement": 10000,
        "receivables": 10000,
        "board": 10000,
        "credit_limit": 10000,
    }


def test_a_fully_credited_invoice_disappears_from_every_surface(shop: Workshop) -> None:
    number = _bill(shop)
    shop.billing.credit(
        number, actor="manager", amount=Money.parse("125.38", "USD"), reason="job redone free"
    )
    owed = _every_surface(shop)
    assert owed == {"statement": 0, "receivables": 0, "board": 0, "credit_limit": 0}
    assert ReportService(shop.database, shop.clock, "USD").receivables() == []
    assert (
        CollectionsService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock)).board()
        == []
    )


def test_a_payment_after_a_credit_closes_the_same_number_everywhere(shop: Workshop) -> None:
    number = _bill(shop)
    shop.billing.credit(
        number, actor="manager", amount=Money.parse("25.38", "USD"), reason="wrong part"
    )
    shop.billing.pay(number, actor="ops", amount=Money.parse("100.00", "USD"))
    owed = _every_surface(shop)
    assert owed == {"statement": 0, "receivables": 0, "board": 0, "credit_limit": 0}


def test_a_refund_puts_the_money_back_on_every_surface(shop: Workshop) -> None:
    number = _bill(shop)
    shop.billing.pay(number, actor="ops", amount=Money.parse("125.38", "USD"))
    shop.billing.refund(
        number, actor="manager", amount=Money.parse("25.38", "USD"), reason="overpaid"
    )
    owed = _every_surface(shop)
    assert owed == {
        "statement": 2538,
        "receivables": 2538,
        "board": 2538,
        "credit_limit": 2538,
    }


def test_a_void_invoice_is_owed_nowhere(shop: Workshop) -> None:
    number = _bill(shop)
    shop.billing.void(number, actor="ops")
    owed = _every_surface(shop)
    assert owed == {"statement": 0, "receivables": 0, "board": 0, "credit_limit": 0}


def test_a_receipt_cannot_be_allocated_to_a_fully_credited_invoice(shop: Workshop) -> None:
    """The oldest bill is settled by its credit note, so the money goes to the next one."""
    first = _bill(shop, "SN-1")
    second = _bill(shop, "SN-2")
    shop.billing.credit(
        first, actor="manager", amount=Money.parse("125.38", "USD"), reason="job redone free"
    )
    receipts = ReceiptService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))
    receipt = receipts.receipt(
        shop.customers.by_code("ACME").id,
        actor="clerk",
        amount=Money.parse("51.53", "USD"),
    )
    assert [allocation.invoice_number for allocation in receipt.allocations] == [second]
    assert receipt.allocations[0].amount == Money(5153)


def test_the_credit_limit_counts_what_credit_notes_took_off(shop: Workshop) -> None:
    customer = shop.customers.by_code("ACME")
    shop.customers.set_credit_limit(
        customer.id, actor="manager", limit=Money.parse("150.00", "USD")
    )
    first = _bill(shop, "SN-1")
    shop.billing.credit(
        first, actor="manager", amount=Money.parse("100.00", "USD"), reason="wrong part"
    )
    # 25.38 still owed on the first job, so a 51.53 bill fits under the 150.00 limit.
    assert _bill(shop, "SN-2") == "INV-2026-00002"


def test_a_second_bill_is_refused_when_the_credit_notes_are_not_enough(shop: Workshop) -> None:
    customer = shop.customers.by_code("ACME")
    shop.customers.set_credit_limit(
        customer.id, actor="manager", limit=Money.parse("130.00", "USD")
    )
    first = _bill(shop, "SN-1")
    shop.billing.credit(
        first, actor="manager", amount=Money.parse("40.00", "USD"), reason="wrong part"
    )
    # 85.38 owed plus a 51.53 bill is 136.91, past the 130.00 limit.
    with pytest.raises(RuleViolationError, match="past its credit limit"):
        _bill(shop, "SN-2")


def test_a_credit_note_gives_back_its_share_of_the_tax(shop: Workshop) -> None:
    """Crediting the gross without the tax leaves the tax report claiming money never collected."""
    number = _bill(shop)
    invoice = shop.billing.invoice_by_number(number)
    assert (invoice.total.minor, invoice.tax.minor) == (12538, 1588)
    shop.billing.credit(
        number, actor="manager", amount=Money.parse("62.69", "USD"), reason="half the job"
    )
    row = shop.database.query_one(
        "SELECT amount_minor, tax_minor FROM credit_notes ORDER BY credited_at DESC LIMIT 1"
    )
    assert row is not None
    assert row["amount_minor"] == 6269
    # Half of 15.88 is 7.94, to the cent.
    assert row["tax_minor"] == 794


def test_the_tax_report_nets_the_credit_notes_against_the_invoices(shop: Workshop) -> None:
    number = _bill(shop)
    shop.billing.credit(
        number, actor="manager", amount=Money.parse("62.69", "USD"), reason="half the job"
    )
    invoiced, credited, net = ReportService(shop.database, shop.clock, "USD").tax_collected(days=30)
    assert invoiced == Money(1588)
    assert credited == Money(794)
    assert net == Money(794)


def test_settling_is_one_rule(shop: Workshop) -> None:
    """Payment plus credit closes a bill; the rule lives in one place now."""
    number = shop.billing.invoice(shop.released(), actor="ops").number
    invoice = shop.billing.invoice_by_number(number)

    assert invoice.settled_by(invoice.total, Money.zero("USD"))
    assert invoice.settled_by(Money(4000), invoice.total - Money(4000))
    assert not invoice.settled_by(Money(4000), Money.zero("USD"))


def test_an_invoice_preview_shows_the_money_and_records_nothing(shop: Workshop) -> None:
    """The preview runs the same checks the write runs, so it cannot promise what would fail."""
    order_id = shop.released()
    before = shop.database.scalar("SELECT count(*) FROM invoices")
    preview = shop.billing.invoice_preview(order_id)
    assert preview.total.minor > 0
    assert preview.tax.minor > 0
    assert preview.subtotal == preview.total - preview.tax
    assert preview.credit_limit is None
    assert preview.headroom_after is None
    assert shop.database.scalar("SELECT count(*) FROM invoices") == before


def test_a_preview_refuses_a_job_that_is_not_released(shop: Workshop) -> None:
    order = shop.orders.open(actor="ops", unit_id=shop.unit.id, reported_fault="noisy")
    with pytest.raises(RuleViolationError):
        shop.billing.invoice_preview(order.id)


def test_a_preview_shows_the_room_left_under_a_limit(shop: Workshop) -> None:
    order_id = shop.released()
    shop.customers.set_credit_limit(
        shop.customers.by_code("ACME").id, actor="ops", limit=Money(100_000)
    )
    preview = shop.billing.invoice_preview(order_id)
    assert preview.credit_limit == Money(100_000)
    assert preview.headroom_after == Money(100_000 - preview.total.minor)
    assert preview.to_json()["headroom_after"]["rendered"] == preview.headroom_after.render()
