"""Receipts: one payment, spread over the invoices an account owes, oldest first."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.receipts import ReceiptService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import WorkOrderState
from cogwright.specs.errors import MoneyError, RuleViolationError
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def receipts(shop: Workshop) -> ReceiptService:
    return ReceiptService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))


def _bill(shop: Workshop, serial: str) -> str:
    """One more whole job on another unit of the same account, billed."""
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
    for state in (WorkOrderState.IN_PROGRESS, WorkOrderState.INSPECTION, WorkOrderState.RELEASED):
        shop.orders.transition(order.id, actor="ops", target=state)
    return shop.billing.invoice(order.id, actor="ops").number


def _account(shop: Workshop) -> str:
    return shop.customers.by_code("ACME").id


def test_a_receipt_settles_the_oldest_invoice_first(
    shop: Workshop, receipts: ReceiptService
) -> None:
    first = _bill(shop, "SN-2")
    second = _bill(shop, "SN-3")
    receipt = receipts.receipt(_account(shop), actor="clerk", amount=Money.parse("51.53", "USD"))
    assert [allocation.invoice_number for allocation in receipt.allocations] == [first]
    assert receipt.allocations[0].outstanding_after == Money.zero("USD")
    assert shop.billing.invoice_by_number(first).state.value == "paid"
    assert shop.billing.invoice_by_number(second).state.value == "issued"


def test_one_receipt_can_cover_several_invoices(shop: Workshop, receipts: ReceiptService) -> None:
    first = _bill(shop, "SN-2")
    second = _bill(shop, "SN-3")
    receipt = receipts.receipt(_account(shop), actor="clerk", amount=Money.parse("70.00", "USD"))
    assert [allocation.invoice_number for allocation in receipt.allocations] == [first, second]
    assert receipt.allocations[0].amount == Money(5153)
    assert receipt.allocations[1].amount == Money(1847)
    assert receipt.allocations[1].outstanding_after == Money(3306)
    assert receipt.allocated == Money(7000)


def test_a_receipt_leaves_the_newer_invoices_alone_when_it_runs_out(
    shop: Workshop, receipts: ReceiptService
) -> None:
    first = _bill(shop, "SN-2")
    second = _bill(shop, "SN-3")
    receipts.receipt(_account(shop), actor="clerk", amount=Money.parse("20.00", "USD"))
    assert shop.billing.invoice_by_number(first).outstanding == Money(3153)
    assert shop.billing.invoice_by_number(second).outstanding == Money(5153)


def test_a_receipt_larger_than_the_account_owes_is_refused(
    shop: Workshop, receipts: ReceiptService
) -> None:
    _bill(shop, "SN-2")
    with pytest.raises(RuleViolationError, match="larger than the account owes") as raised:
        receipts.receipt(_account(shop), actor="clerk", amount=Money.parse("90.00", "USD"))
    assert raised.value.context["owed"] == "51.53"


def test_a_receipt_on_a_settled_account_is_refused(
    shop: Workshop, receipts: ReceiptService
) -> None:
    number = _bill(shop, "SN-2")
    shop.billing.pay(number, actor="ops", amount=Money.parse("51.53", "USD"))
    with pytest.raises(RuleViolationError, match="nothing is owed"):
        receipts.receipt(_account(shop), actor="clerk", amount=Money.parse("10.00", "USD"))


def test_a_receipt_must_be_a_positive_amount(shop: Workshop, receipts: ReceiptService) -> None:
    _bill(shop, "SN-2")
    with pytest.raises(MoneyError, match="positive amount"):
        receipts.receipt(_account(shop), actor="clerk", amount=Money.zero("USD"))


def test_a_receipt_in_another_currency_is_refused_by_the_payment_rule(
    shop: Workshop, receipts: ReceiptService
) -> None:
    _bill(shop, "SN-2")
    with pytest.raises(MoneyError, match="invoice currency"):
        receipts.receipt(_account(shop), actor="clerk", amount=Money.parse("10.00", "EUR"))


def test_a_receipt_is_written_into_the_audit_trail(
    shop: Workshop, receipts: ReceiptService
) -> None:
    first = _bill(shop, "SN-2")
    receipt = receipts.receipt(_account(shop), actor="clerk", amount=Money.parse("51.53", "USD"))
    entries = AuditTrail(shop.database, shop.clock).history(
        entity="customer", entity_id=_account(shop)
    )
    assert next(entry.action for entry in entries) == "customer.receipt"
    assert entries[0].payload == {
        "receipt": receipt.id,
        "amount": "51.53",
        "invoices": [first],
    }


def test_a_refused_receipt_moves_no_invoice(shop: Workshop, receipts: ReceiptService) -> None:
    first = _bill(shop, "SN-2")
    with pytest.raises(RuleViolationError):
        receipts.receipt(_account(shop), actor="clerk", amount=Money.parse("99.00", "USD"))
    assert shop.billing.invoice_by_number(first).outstanding == Money(5153)


def test_a_receipt_spreads_over_what_is_left_after_credit_notes(
    shop: Workshop, receipts: ReceiptService
) -> None:
    """The oldest bill takes only what it still needs, and the note is not paid twice."""
    first = _bill(shop, "SN-2")
    second = _bill(shop, "SN-3")
    shop.billing.credit(first, actor="ops", amount=Money(4000), reason="goodwill")
    first_left = shop.billing.invoice_by_number(first).outstanding
    second_left = shop.billing.invoice_by_number(second).outstanding
    account = shop.customers.by_code("ACME").id

    receipt = receipts.receipt(account, actor="ops", amount=first_left + second_left)

    assert [allocation.invoice_number for allocation in receipt.allocations] == [first, second]
    assert shop.billing.invoice_by_number(first).outstanding == Money.zero("USD")
    assert shop.billing.invoice_by_number(second).outstanding == Money.zero("USD")
    assert receipt.amount == first_left + second_left


def test_a_preview_names_the_invoices_the_receipt_would_settle(
    shop: Workshop, receipts: ReceiptService
) -> None:
    first = _bill(shop, "SN-2")
    second = _bill(shop, "SN-3")
    preview = receipts.preview(_account(shop), amount=Money.parse("60.00", "USD"))
    assert [allocation.invoice_number for allocation in preview.allocations] == [first, second]
    assert preview.allocations[0].amount == Money(5153)
    assert preview.allocations[1].amount == Money(847)
    assert preview.allocations[1].outstanding_after == Money(4306)


def test_a_preview_writes_nothing(shop: Workshop, receipts: ReceiptService) -> None:
    number = _bill(shop, "SN-2")
    before = shop.billing.invoice_by_number(number).outstanding
    preview = receipts.preview(_account(shop), amount=Money.parse("20.00", "USD"))
    assert preview.owed_before == before
    assert shop.billing.invoice_by_number(number).outstanding == before
    assert shop.database.scalar("SELECT count(*) FROM invoice_payments") == 0


def test_the_preview_and_the_receipt_make_the_same_split(
    shop: Workshop, receipts: ReceiptService
) -> None:
    _bill(shop, "SN-2")
    _bill(shop, "SN-3")
    preview = receipts.preview(_account(shop), amount=Money.parse("70.00", "USD"))
    receipt = receipts.receipt(_account(shop), actor="clerk", amount=Money.parse("70.00", "USD"))
    assert [(a.invoice_number, a.amount) for a in preview.allocations] == [
        (a.invoice_number, a.amount) for a in receipt.allocations
    ]
    assert preview.owed_after == receipt.allocations[-1].outstanding_after


def test_a_preview_of_more_than_is_owed_is_refused(
    shop: Workshop, receipts: ReceiptService
) -> None:
    _bill(shop, "SN-2")
    owed = receipts.preview(_account(shop), amount=Money.parse("1.00", "USD")).owed_before
    with pytest.raises(RuleViolationError):
        receipts.preview(_account(shop), amount=owed + owed)


def test_a_preview_needs_a_positive_amount(shop: Workshop, receipts: ReceiptService) -> None:
    _bill(shop, "SN-2")
    with pytest.raises(MoneyError):
        receipts.preview(_account(shop), amount=Money.zero("USD"))
