"""A refund and a credit note on the same bill, in either order.

The refund moves money back and the credit note moves the debt; the tax follows the note,
not the transfer. These are the paths where a shop gets it wrong on paper, so the reports
are asked to agree on them.
"""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.reports import ReportService
from cogwright.domain.statements import StatementService
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: object, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)  # type: ignore[arg-type]


def _reports(shop: Workshop) -> ReportService:
    return ReportService(shop.database, shop.clock, "USD")


def _statement(shop: Workshop) -> StatementService:
    return StatementService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))


def _account(shop: Workshop) -> str:
    return shop.customers.by_code("ACME").id


def test_a_refund_then_a_credit_returns_the_tax_of_the_credit_only(shop: Workshop) -> None:
    number = shop.billing.invoice(shop.released(), actor="ops").number
    invoice = shop.billing.invoice_by_number(number)
    tax = invoice.tax
    shop.billing.pay(number, actor="ops", amount=invoice.total)
    shop.billing.refund(number, actor="ops", amount=Money(4000), reason="returned work")
    shop.billing.credit(number, actor="ops", amount=Money(4000), reason="returned work")

    after = shop.billing.invoice_by_number(number)
    invoiced, credited, net = _reports(shop).tax_collected(days=90)

    assert after.outstanding == Money.zero("USD")
    assert invoiced == tax
    assert net == tax - credited
    assert credited.minor > 0, "the note carries its share of the tax"
    assert _statement(shop).statement(_account(shop)).outstanding == Money.zero("USD")


def test_a_credit_then_a_refund_leaves_the_bill_owing_again(shop: Workshop) -> None:
    number = shop.billing.invoice(shop.released(), actor="ops").number
    invoice = shop.billing.invoice_by_number(number)
    shop.billing.credit(number, actor="ops", amount=Money(4000), reason="goodwill")
    owing = shop.billing.invoice_by_number(number).outstanding
    shop.billing.pay(number, actor="ops", amount=owing)
    shop.billing.refund(number, actor="ops", amount=owing, reason="returned work")

    after = shop.billing.invoice_by_number(number)
    invoiced, credited, net = _reports(shop).tax_collected(days=90)

    assert after.outstanding == owing, "money went back, so the bill is owed again"
    assert invoiced == invoice.tax
    assert net == invoiced - credited
    assert _statement(shop).statement(_account(shop)).outstanding == owing


def test_a_refund_without_a_credit_leaves_the_tax_where_it_was(shop: Workshop) -> None:
    """The transfer is not a tax event: only a credit note gives tax back."""
    number = shop.billing.invoice(shop.released(), actor="ops").number
    invoice = shop.billing.invoice_by_number(number)
    shop.billing.pay(number, actor="ops", amount=invoice.total)
    shop.billing.refund(number, actor="ops", amount=Money(4000), reason="overpaid")

    invoiced, credited, net = _reports(shop).tax_collected(days=90)

    assert invoiced == invoice.tax
    assert credited == Money.zero("USD")
    assert net == invoice.tax


def test_a_credited_bill_cannot_then_be_voided(shop: Workshop) -> None:
    """A credit note and a void are two ways to say the bill does not stand.

    Voiding a credited bill used to be allowed, and it left the tax report counting tax
    given back against a bill that no longer existed: net tax went negative.
    """
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.credit(number, actor="ops", amount=Money(4000), reason="goodwill")

    with pytest.raises(Exception, match="credit"):
        shop.billing.void(number, actor="ops")

    invoiced, credited, net = _reports(shop).tax_collected(days=90)
    assert net == invoiced - credited
    assert net.minor >= 0


def test_tax_credited_off_an_older_bill_does_not_make_the_window_negative(
    shop: Workshop, database: Database, clock: object
) -> None:
    """The report is about one period's bills, both sides of it.

    A bill issued before the window and credited inside it made "tax invoiced less tax
    credited" negative: the credit was counted and the bill it came off was not.
    """
    from datetime import timedelta

    from cogwright.domain.billing import BillingService
    from cogwright.specs.clock import FixedClock

    number = shop.billing.invoice(shop.released(), actor="ops").number
    later = shop.clock.now() + timedelta(days=100)
    billing = BillingService(
        database,
        FixedClock(later),
        AuditTrail(database, FixedClock(later)),
        tax_rate_basis_points=1450,
    )
    billing.credit(number, actor="ops", amount=Money(2000), reason="goodwill")

    invoiced, credited, net = ReportService(database, FixedClock(later), "USD").tax_collected(
        days=90
    )

    assert invoiced == Money.zero("USD")
    assert credited == Money.zero("USD"), "a bill outside the window is not in it, either side"
    assert net == Money.zero("USD")
