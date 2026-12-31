"""Statements of account: the invoice, the payment and the notice, in order."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.collections import CollectionsService
from cogwright.domain.receipts import ReceiptService
from cogwright.domain.statements import StatementService
from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import ValidationError
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def statements(shop: Workshop) -> StatementService:
    return StatementService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))


def _invoiced(shop: Workshop) -> str:
    return shop.billing.invoice(shop.released(), actor="ops").number


def _account(shop: Workshop) -> str:
    return shop.customers.by_code("ACME").id


def test_an_invoice_and_a_payment_read_as_one_running_balance(
    shop: Workshop, statements: StatementService
) -> None:
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money.parse("25.38", "USD"))
    statement = statements.statement(_account(shop))
    assert [(line.kind, line.reference) for line in statement.lines] == [
        ("invoice", number),
        ("payment", number),
    ]
    assert statement.lines[0].debit == Money(12538)
    assert statement.lines[0].balance == Money(12538)
    assert statement.lines[1].credit == Money(2538)
    assert statement.lines[1].balance == Money(10000)
    assert statement.invoiced == Money(12538)
    assert statement.paid == Money(2538)
    assert statement.outstanding == Money(10000)
    assert statement.opening == Money.zero("USD")


def test_a_receipt_shows_as_its_own_payments(shop: Workshop, statements: StatementService) -> None:
    first = shop.billing.invoice(shop.released(), actor="ops").number
    receipts = ReceiptService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))
    receipts.receipt(_account(shop), actor="clerk", amount=Money.parse("25.38", "USD"))
    statement = statements.statement(_account(shop))
    assert [line.kind for line in statement.lines] == ["invoice", "payment"]
    assert statement.lines[1].reference == first
    assert statement.outstanding == Money(10000)


def test_a_notice_appears_on_the_statement_without_moving_the_balance(
    shop: Workshop, statements: StatementService
) -> None:
    shop.billing.invoice(shop.released(), actor="ops")
    later = FixedClock(
        shop.clock.now().replace(year=shop.clock.now().year)
        + __import__("datetime").timedelta(days=60)
    )
    collections = CollectionsService(shop.database, later, AuditTrail(shop.database, later))
    collections.chase("INV-2026-00001", actor="clerk")
    statement = StatementService(shop.database, later, AuditTrail(shop.database, later)).statement(
        _account(shop)
    )
    assert [line.kind for line in statement.lines] == ["invoice", "notice"]
    assert statement.lines[1].debit == Money.zero("USD")
    assert statement.lines[1].credit == Money.zero("USD")
    assert statement.lines[1].balance == Money(12538)
    assert "second_notice" in statement.lines[1].reference
    assert statement.notices == 1


def test_a_statement_since_a_date_opens_at_what_came_before(
    shop: Workshop, statements: StatementService
) -> None:
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money.parse("25.38", "USD"))
    statement = statements.statement(_account(shop), since="2026-03-04")
    assert statement.opening == Money.zero("USD")
    assert len(statement.lines) == 2
    later = statements.statement(_account(shop), since="2026-03-05")
    assert later.lines == ()
    assert later.opening == Money(10000)
    assert later.outstanding == Money(10000)


def test_a_statement_refuses_a_date_it_cannot_read(
    shop: Workshop, statements: StatementService
) -> None:
    with pytest.raises(ValidationError, match="since must be a date"):
        statements.statement(_account(shop), since="last tuesday")


def test_an_account_with_nothing_on_it_has_an_empty_statement(
    shop: Workshop, statements: StatementService
) -> None:
    statement = statements.statement(_account(shop))
    assert statement.lines == ()
    assert statement.outstanding == Money.zero("USD")


def test_a_void_invoice_does_not_leave_a_debt_on_the_statement(
    shop: Workshop, statements: StatementService
) -> None:
    """The charge and its reversal must leave no debt."""
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.void(number, actor="ops")

    statement = statements.statement(_account(shop))

    assert statement.outstanding == Money(0)
    assert [(line.kind, line.balance.minor) for line in statement.lines] == [
        ("invoice", 12538),
        ("void", 0),
    ]


def test_a_statement_totals_what_was_given_up_and_what_came_back(
    shop: Workshop, statements: StatementService
) -> None:
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="gone", amount=Money(800))
    statement = statements.statement(_account(shop))
    assert statement.write_offs == 1
    assert statement.given_up_money == Money(800)
    assert statement.came_back_money == Money(0)
    assert statement.to_json()["given_up"]["rendered"] == "8.00"


def test_a_recovery_is_totalled_apart_from_the_write_off(
    shop: Workshop, statements: StatementService
) -> None:
    number = _invoiced(shop)
    total = shop.billing.invoice_by_number(number).total
    shop.billing.write_off(number, actor="manager", reason="gone")
    shop.billing.pay(number, actor="ops", amount=Money(300))
    statement = statements.statement(_account(shop))
    assert statement.recoveries == 1
    assert statement.came_back_money == Money(300)
    assert statement.given_up_money == total
    assert statement.outstanding == Money(0)


def test_a_window_leaves_out_the_write_off_before_it(
    shop: Workshop, statements: StatementService
) -> None:
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="gone", amount=Money(500))
    later = statements.statement(_account(shop), since="2026-04-01")
    assert later.write_offs == 0
    assert later.given_up_money == Money(0)


def test_a_statement_read_as_it_stood_leaves_out_later_money(
    shop: Workshop, statements: StatementService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(2000))
    # Dated a week after the statement's day, which is when the money would really arrive.
    shop.database.execute("UPDATE invoice_payments SET paid_at = '2026-03-11T09:00:00.000Z'")
    as_at = statements.statement(_account(shop), as_of="2026-03-04")
    assert [line.kind for line in as_at.lines] == ["invoice"]
    assert as_at.outstanding == Money(12538)
    assert as_at.paid == Money(0)


def test_a_statement_read_as_it_stood_keeps_money_from_that_day(
    shop: Workshop, statements: StatementService
) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(2000))
    as_at = statements.statement(_account(shop), as_of="2026-03-04")
    assert as_at.to_json()["as_of"] == "2026-03-04"
    whole = statements.statement(_account(shop))
    assert [line.kind for line in whole.lines] == ["invoice", "payment"]
    assert whole.outstanding == Money(10538)


def test_a_window_that_ends_before_it_starts_is_refused(
    shop: Workshop, statements: StatementService
) -> None:
    with pytest.raises(ValidationError):
        statements.statement(_account(shop), since="2026-04-01", as_of="2026-03-01")


def test_a_malformed_as_of_is_refused(shop: Workshop, statements: StatementService) -> None:
    with pytest.raises(ValidationError):
        statements.statement(_account(shop), as_of="2026-3-4")


def test_a_statement_until_a_date_stops_before_it(
    shop: Workshop, statements: StatementService
) -> None:
    """A statement to the first of April stops before it: that day belongs to the next one."""
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money.parse("25.38", "USD"))

    statement = statements.statement(_account(shop), until="2026-03-04")
    assert statement.lines == ()
    assert statement.outstanding == Money.zero("USD")
    assert statement.until == "2026-03-04"

    whole = statements.statement(_account(shop), until="2026-03-05")
    assert len(whole.lines) == 2
    assert whole.outstanding == Money(10000)


def test_a_window_opens_at_what_came_before_and_stops_at_its_end(
    shop: Workshop, statements: StatementService
) -> None:
    """Two statements that meet at a midnight share no movement, so a month adds up."""
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money.parse("25.38", "USD"))
    shop.database.execute("UPDATE invoice_payments SET paid_at = '2026-04-10T09:00:00.000Z'")

    march = statements.statement(_account(shop), since="2026-03-01", until="2026-04-01")
    april = statements.statement(_account(shop), since="2026-04-01", until="2026-05-01")

    assert [line.kind for line in march.lines] == ["invoice"]
    assert [line.kind for line in april.lines] == ["payment"]
    # The April statement opens on what March left owing, which is how a customer reads it.
    assert april.opening == march.outstanding


def test_a_statement_window_that_ends_before_it_starts_is_refused(
    shop: Workshop, statements: StatementService
) -> None:
    """A window with no days in it is a mistake, not an empty statement."""
    with pytest.raises(ValidationError, match="the window ends before it starts"):
        statements.statement(_account(shop), since="2026-04-01", until="2026-03-01")
    with pytest.raises(ValidationError, match="the window ends before it starts"):
        statements.statement(_account(shop), since="2026-03-01", until="2026-03-01")


def test_a_statement_refuses_an_until_it_cannot_read(
    shop: Workshop, statements: StatementService
) -> None:
    """The end of the window is read by the same rule as the start."""
    with pytest.raises(ValidationError, match="until must be a date"):
        statements.statement(_account(shop), until="the end of the month")
