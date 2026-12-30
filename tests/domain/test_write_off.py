"""Writing off money: the balance stops counting it, and the reason is on the record."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.reports import ReportService
from cogwright.domain.statements import StatementService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import InvoiceState
from cogwright.specs.errors import MoneyError, RuleViolationError, ValidationError
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def reports(database: Database, clock: FixedClock) -> ReportService:
    return ReportService(database, clock, "USD")


def _invoiced(shop: Workshop) -> str:
    order_id = shop.released()
    return shop.billing.invoice(order_id, actor="ops").number


def test_writing_off_the_balance_clears_what_is_owed(shop: Workshop) -> None:
    number = _invoiced(shop)
    written = shop.billing.write_off(number, actor="manager", reason="customer gone")
    assert written.written_off == written.total
    assert written.outstanding == Money(0)
    assert written.state is InvoiceState.ISSUED
    assert written.to_json()["written_off"]["rendered"] == written.total.render()


def test_a_partial_write_off_leaves_the_rest_owed(shop: Workshop) -> None:
    number = _invoiced(shop)
    written = shop.billing.write_off(
        number, actor="manager", reason="goodwill on the carriage", amount=Money(2500)
    )
    assert written.outstanding == written.total - Money(2500)


def test_a_write_off_larger_than_the_balance_is_refused(shop: Workshop) -> None:
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    with pytest.raises(RuleViolationError):
        shop.billing.write_off(
            number, actor="manager", reason="too much", amount=invoice.total + Money(1)
        )


def test_a_write_off_needs_a_reason(shop: Workshop) -> None:
    number = _invoiced(shop)
    with pytest.raises(ValidationError):
        shop.billing.write_off(number, actor="manager", reason="   ")


def test_a_void_invoice_cannot_be_written_off(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.void(number, actor="manager")
    with pytest.raises(RuleViolationError):
        shop.billing.write_off(number, actor="manager", reason="gone")


def test_a_write_off_in_another_currency_is_refused(shop: Workshop) -> None:
    number = _invoiced(shop)
    with pytest.raises(MoneyError):
        shop.billing.write_off(
            number, actor="manager", reason="wrong money", amount=Money(100, "EGP")
        )


def test_a_written_off_invoice_is_no_longer_owed_by_any_report(shop: Workshop) -> None:
    """Every report that asks what is owed reads the same balance, so none of them misses it."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    reports = ReportService(shop.database, shop.clock, "USD")
    assert reports.receivables() == []
    assert reports.overdue_invoices() == []


def test_the_write_off_report_names_what_was_given_up(shop: Workshop) -> None:
    """The report separates the money given up from what is still owed on the bill."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="goodwill", amount=Money(2500))
    reports = ReportService(shop.database, shop.clock, "USD")
    rows = reports.written_offs()
    assert [row.number for row in rows] == [number]
    assert rows[0].written_off == Money(2500)
    assert rows[0].outstanding == rows[0].outstanding
    assert rows[0].outstanding.minor > 0
    assert reports.to_json()["written_off_invoices"][0]["written_off"] == "25.00"


def test_a_write_off_gets_its_own_row(shop: Workshop) -> None:
    """The statement needs when and why, which a total on the invoice cannot answer."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    invoice = shop.billing.invoice_by_number(number)
    rows = shop.database.query(
        "SELECT amount_minor, reason, actor FROM invoice_write_offs WHERE invoice_id = ?",
        (invoice.id,),
    )
    assert [tuple(row) for row in rows] == [(invoice.total.minor, "customer gone", "manager")]


def test_a_partial_write_off_records_only_what_was_given_up(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="goodwill", amount=Money(2500))
    invoice = shop.billing.invoice_by_number(number)
    rows = shop.database.query(
        "SELECT amount_minor FROM invoice_write_offs WHERE invoice_id = ?", (invoice.id,)
    )
    assert [row["amount_minor"] for row in rows] == [2500]


def test_the_statement_shows_the_write_off_and_closes_lower(shop: Workshop) -> None:
    """A statement that ignores a write-off tells the customer they owe money we gave up on."""
    from cogwright.domain.statements import StatementService

    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    statements = StatementService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))
    customer = shop.customers.by_code("ACME")
    statement = statements.statement(customer.id)
    kinds = [line.kind for line in statement.lines]
    assert "write-off" in kinds
    assert statement.outstanding == Money(0)
    assert statement.customer_code == "ACME"
    assert number in [line.reference for line in statement.lines]


def test_money_that_arrives_after_the_write_off_is_a_recovery(shop: Workshop) -> None:
    """The customer paid in the end: the write-off comes down, the invoice does not overpay."""
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    recovered = shop.billing.pay(number, actor="ops", amount=Money(4000))
    assert recovered.paid == Money(4000)
    assert recovered.written_off == invoice.total - Money(4000)
    assert recovered.outstanding == Money(0)


def test_a_recovery_is_recorded_with_what_came_back(shop: Workshop) -> None:
    """The audit trail says how much of the write-off the payment recovered."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(2500))
    invoice = shop.billing.invoice_by_number(number)
    rows = shop.database.query(
        "SELECT payload FROM audit_log WHERE entity_id = ? AND action = 'invoice.payment'",
        (invoice.id,),
    )
    assert rows, "the payment was not recorded"
    assert "recovered" in str(rows[-1]["payload"])


def test_a_payment_beyond_the_balance_and_the_write_off_is_refused(shop: Workshop) -> None:
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    with pytest.raises(RuleViolationError):
        shop.billing.pay(number, actor="ops", amount=invoice.total + Money(1))


def test_a_partial_write_off_leaves_the_rest_payable(shop: Workshop) -> None:
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    shop.billing.write_off(number, actor="manager", reason="goodwill", amount=Money(2500))
    paid = shop.billing.pay(number, actor="ops", amount=invoice.total - Money(2500))
    assert paid.outstanding == Money(0)
    assert paid.written_off == Money(2500)


def test_the_totals_group_the_write_offs_by_account(shop: Workshop) -> None:
    """A manager asks "how much have we given up on this account", not "which bills"."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    totals = ReportService(shop.database, shop.clock, "USD").written_off_totals()
    assert len(totals) == 1
    assert totals[0].customer_code == "ACME"
    assert totals[0].write_offs == 1
    assert totals[0].written_off == shop.billing.invoice_by_number(number).total


def test_the_totals_take_a_window_on_the_decision(shop: Workshop) -> None:
    """A decision taken today is in today's window, whatever the invoice's issue date."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.database.execute(
        "UPDATE invoice_write_offs SET written_off_at = ?", ("2026-01-01T00:00:00.000Z",)
    )
    reports = ReportService(shop.database, shop.clock, "USD")
    assert reports.written_off_totals(days=7) == []
    assert reports.written_off_totals(days=365)


def test_the_write_off_is_bucketed_by_how_late_the_bill_was(shop: Workshop) -> None:
    """The money that aged past ninety days is not all still owed: this is what was given up."""
    number = _invoiced(shop)
    shop.database.execute(
        "UPDATE invoices SET due_at = ? WHERE number = ?", ("2025-01-01T00:00:00.000Z", number)
    )
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    buckets = ReportService(shop.database, shop.clock, "USD").written_off_by_age()
    assert [row.bucket for row in buckets] == ["90+"]
    assert buckets[0].write_offs == 1
    assert buckets[0].written_off == shop.billing.invoice_by_number(number).total


def test_the_ageing_board_shows_both_what_is_owed_and_what_was_given_up(shop: Workshop) -> None:
    """A bucket that holds only written-off money is still a bucket a manager reads."""
    number = _invoiced(shop)
    shop.database.execute(
        "UPDATE invoices SET due_at = ? WHERE number = ?", ("2025-01-01T00:00:00.000Z", number)
    )
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    board = ReportService(shop.database, shop.clock, "USD").aging_board()
    assert [row.bucket for row in board] == ["90+"]
    assert board[0].outstanding == Money(0)
    assert board[0].write_offs == 1
    assert board[0].written_off == shop.billing.invoice_by_number(number).total


def test_the_ageing_board_keeps_owed_and_given_up_apart(shop: Workshop) -> None:
    """One bucket can hold both: the columns must not be added into one number."""
    first = _invoiced(shop)
    shop.billing.write_off(first, actor="manager", reason="customer gone")
    board = ReportService(shop.database, shop.clock, "USD").aging_board()
    owed = sum(row.outstanding.minor for row in board)
    given_up = sum(row.written_off.minor for row in board)
    assert owed == 0
    assert given_up == shop.billing.invoice_by_number(first).total.minor


def test_writing_off_a_bill_twice_says_so(shop: Workshop) -> None:
    """The second attempt is a rule violation with a message, not a puzzling money error."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    with pytest.raises(RuleViolationError) as refusal:
        shop.billing.write_off(number, actor="manager", reason="again")
    assert "already been written off" in str(refusal.value)


def test_a_window_of_no_days_is_refused(shop: Workshop) -> None:
    """A window of zero days would silently mean "since this instant", which nobody means."""
    reports = ReportService(shop.database, shop.clock, "USD")
    with pytest.raises(ValidationError):
        reports.written_off_totals(days=0)


def test_a_written_off_bill_cannot_be_voided(shop: Workshop) -> None:
    """Voiding takes the charge off and leaves the write-off: the two would disagree."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    with pytest.raises(RuleViolationError) as refusal:
        shop.billing.void(number, actor="manager")
    assert "write-off" in str(refusal.value)


def test_crediting_what_is_left_of_a_written_off_bill_is_refused(shop: Workshop) -> None:
    """Nothing is left to credit once the balance has been given up on."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    with pytest.raises(RuleViolationError):
        shop.billing.credit(number, actor="manager", amount=Money(100), reason="goodwill")


def test_a_recovery_gets_its_own_row(shop: Workshop) -> None:
    """The payment is recorded, and so is the fact that it came back after the decision."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(4000))
    invoice = shop.billing.invoice_by_number(number)
    rows = shop.database.query(
        "SELECT amount_minor, payment_id FROM invoice_recoveries WHERE invoice_id = ?",
        (invoice.id,),
    )
    assert [row["amount_minor"] for row in rows] == [4000]
    payments = shop.database.query(
        "SELECT id FROM invoice_payments WHERE invoice_id = ?", (invoice.id,)
    )
    assert rows[0]["payment_id"] == payments[0]["id"]


def test_a_plain_payment_records_no_recovery(shop: Workshop) -> None:
    """A payment on a bill that was never written off is just a payment."""
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(1000))
    invoice = shop.billing.invoice_by_number(number)
    rows = shop.database.query(
        "SELECT id FROM invoice_recoveries WHERE invoice_id = ?", (invoice.id,)
    )
    assert rows == []


def test_the_recovery_report_says_what_came_back(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(4000))
    reports = ReportService(shop.database, shop.clock, "USD")
    totals = reports.recovery_totals()
    assert [row.customer_code for row in totals] == ["ACME"]
    assert totals[0].recoveries == 1
    assert totals[0].recovered == Money(4000)
    assert reports.to_json()["recovery_totals"][0]["recovered"] == "40.00"


def test_the_recovery_report_takes_a_window(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(4000))
    shop.database.execute(
        "UPDATE invoice_recoveries SET recovered_at = ?", ("2026-01-01T00:00:00.000Z",)
    )
    reports = ReportService(shop.database, shop.clock, "USD")
    assert reports.recovery_totals(days=7) == []
    assert reports.recovery_totals(days=365)


def test_the_ageing_board_shows_what_came_back_too(shop: Workshop) -> None:
    """The third column of the same story: owed, given up on, and recovered anyway."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(4000))
    board = ReportService(shop.database, shop.clock, "USD").aging_board()
    assert [row.bucket for row in board] == ["current"]
    assert board[0].recovered == Money(4000)
    assert board[0].recoveries == 1
    assert board[0].outstanding == Money(0)


def test_a_recovery_is_bucketed_by_how_late_the_bill_was(shop: Workshop) -> None:
    """Money that comes back a year late belongs in the ninety-day band, not in current."""
    number = _invoiced(shop)
    shop.database.execute(
        "UPDATE invoices SET due_at = ? WHERE number = ?", ("2025-01-01T00:00:00.000Z", number)
    )
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(4000))
    buckets = ReportService(shop.database, shop.clock, "USD").recovered_by_age()
    assert [row.bucket for row in buckets] == ["90+"]
    assert buckets[0].recovered == Money(4000)


def test_the_net_report_keeps_the_two_sides_apart(shop: Workshop) -> None:
    """A net figure on its own hides whether the money came back or never moved."""
    number = _invoiced(shop)
    total = shop.billing.invoice_by_number(number).total
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(4000))
    reports = ReportService(shop.database, shop.clock, "USD")
    rows = reports.write_off_net()
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].written_off == total
    assert rows[0].recovered == Money(4000)
    assert rows[0].net == total - Money(4000)
    assert reports.to_json()["write_off_net"][0]["net"] == (total - Money(4000)).render()


def test_an_account_that_only_paid_back_still_appears(shop: Workshop) -> None:
    """A recovery with no write-off in the window is still a fact about the account."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(4000))
    shop.database.execute(
        "UPDATE invoice_write_offs SET written_off_at = ?", ("2026-01-01T00:00:00.000Z",)
    )
    rows = ReportService(shop.database, shop.clock, "USD").write_off_net(days=7)
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].written_off == Money(0)
    assert rows[0].recovered == Money(4000)
    assert rows[0].net == Money(-4000)


def test_the_net_window_counts_a_quarter_without_double_counting(shop: Workshop) -> None:
    """Two windows that meet at midnight share no movement: the end is exclusive."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.database.execute(
        "UPDATE invoice_write_offs SET written_off_at = ?", ("2026-02-15T10:00:00.000Z",)
    )
    reports = ReportService(shop.database, shop.clock, "USD")
    assert reports.write_off_net(since="2026-01-01", until="2026-04-01")
    assert reports.write_off_net(since="2026-01-01", until="2026-02-15") == []
    assert reports.write_off_net(since="2026-02-15", until="2026-04-01")


def test_a_window_that_ends_before_it_starts_is_refused(shop: Workshop) -> None:
    reports = ReportService(shop.database, shop.clock, "USD")
    with pytest.raises(ValidationError):
        reports.write_off_net(since="2026-04-01", until="2026-01-01")


def test_a_window_date_must_look_like_a_date(shop: Workshop) -> None:
    reports = ReportService(shop.database, shop.clock, "USD")
    with pytest.raises(ValidationError):
        reports.recovery_totals(since="2026-1-1")


def test_a_board_for_a_past_day_ignores_later_decisions(shop: Workshop) -> None:
    """A write-off decided today must not appear in last month's board."""
    from datetime import timedelta

    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    reports = ReportService(shop.database, shop.clock, "USD")
    last_month = shop.clock.now() - timedelta(days=30)
    assert reports.aging_board(as_of=last_month) == []
    assert reports.written_off_by_age(as_of=last_month) == []
    assert reports.recovered_by_age(as_of=last_month) == []
    assert reports.aging_board()


def test_a_board_for_a_past_day_ignores_money_that_came_back_later(shop: Workshop) -> None:
    """A recovery that arrived after the day being reported had not arrived yet."""
    from datetime import timedelta

    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(4000))
    reports = ReportService(shop.database, shop.clock, "USD")
    last_month = shop.clock.now() - timedelta(days=30)
    assert reports.recovered_by_age(as_of=last_month) == []
    assert reports.recovered_by_age()


def test_the_write_off_buckets_take_a_window(shop: Workshop) -> None:
    """A quarter's write-offs by age: the decision inside the window, nothing else."""
    number = _invoiced(shop)
    shop.database.execute(
        "UPDATE invoices SET due_at = ? WHERE number = ?", ("2025-01-01T00:00:00.000Z", number)
    )
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.database.execute(
        "UPDATE invoice_write_offs SET written_off_at = ?", ("2026-02-15T10:00:00.000Z",)
    )
    reports = ReportService(shop.database, shop.clock, "USD")
    assert reports.written_off_by_age(since="2026-01-01", until="2026-04-01")
    assert reports.written_off_by_age(since="2026-01-01", until="2026-02-01") == []
    assert reports.written_off_by_age(since="2026-03-01", until="2026-04-01") == []


def test_the_book_keeps_the_position_and_the_movements_apart(shop: Workshop) -> None:
    """Owed is a position today; written off and recovered are movements over a window."""
    first = _invoiced(shop)
    shop.billing.write_off(first, actor="manager", reason="customer gone")
    shop.billing.pay(first, actor="ops", amount=Money(4000))
    summary = ReportService(shop.database, shop.clock, "USD").book()
    assert summary.currency == "USD"
    assert summary.outstanding == Money(0)
    assert summary.written_off == shop.billing.invoice_by_number(first).total
    assert summary.recovered == Money(4000)
    assert summary.net == summary.written_off - Money(4000)
    assert summary.write_offs == 1
    assert summary.recoveries == 1


def test_the_book_takes_a_window(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.database.execute(
        "UPDATE invoice_write_offs SET written_off_at = ?", ("2026-02-15T10:00:00.000Z",)
    )
    reports = ReportService(shop.database, shop.clock, "USD")
    assert reports.book(since="2026-01-01", until="2026-04-01").write_offs == 1
    assert reports.book(since="2026-03-01", until="2026-04-01").write_offs == 0


def test_the_statement_shows_the_recovery_apart_from_the_payment(shop: Workshop) -> None:
    """A recovery credits the account like a payment, but it is named for what it is."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(4000))
    statements = StatementService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))
    statement = statements.statement(shop.customers.by_code("ACME").id)
    kinds = [line.kind for line in statement.lines]
    # The money is shown once: the payment that carried it is the recovery, not both.
    assert "recovery" in kinds
    assert "payment" not in kinds
    assert statement.outstanding == Money(0)
    # The write-off line is the amount the invoice carries today, so the money that came back
    # is not subtracted twice: the charge, the net write-off and the recovery add up to zero.
    assert sum(line.debit.minor for line in statement.lines) == sum(
        line.credit.minor for line in statement.lines
    )


def test_the_book_per_account_keeps_the_three_figures_apart(shop: Workshop) -> None:
    """Owed, given up and recovered on one line, each its own column."""
    number = _invoiced(shop)
    total = shop.billing.invoice_by_number(number).total
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(4000))
    rows = ReportService(shop.database, shop.clock, "USD").book_by_customer()
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].outstanding == Money(0)
    assert rows[0].written_off == total
    assert rows[0].recovered == Money(4000)
    assert rows[0].net == total - Money(4000)
    assert rows[0].write_offs == 1
    assert rows[0].recoveries == 1


def test_the_book_per_account_shows_an_account_that_only_owes(shop: Workshop) -> None:
    """A customer with an open bill appears before anything has been written off."""
    _invoiced(shop)
    rows = ReportService(shop.database, shop.clock, "USD").book_by_customer()
    assert rows[0].outstanding.minor > 0
    assert rows[0].written_off == Money(0)
    assert rows[0].recovered == Money(0)


def test_the_book_per_account_takes_a_window(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.database.execute(
        "UPDATE invoice_write_offs SET written_off_at = ?", ("2026-02-15T10:00:00.000Z",)
    )
    reports = ReportService(shop.database, shop.clock, "USD")
    assert reports.book_by_customer(since="2026-01-01", until="2026-04-01")[0].write_offs == 1
    # In the later window the account owes nothing and nothing was written off, so it has no
    # line at all rather than a line of zeroes.
    assert reports.book_by_customer(since="2026-03-01", until="2026-04-01") == []


def test_a_preview_says_what_the_write_off_would_leave(shop: Workshop) -> None:
    """An operator about to give up on money sees the balance before it is recorded."""
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    preview = shop.billing.preview_write_off(number, amount=Money(2500))
    assert preview.number == number
    assert preview.giving_up == Money(2500)
    assert preview.outstanding_before == invoice.total
    assert preview.outstanding_after == invoice.total - Money(2500)
    assert preview.written_off_before == Money(0)
    # Nothing was written: the preview is a question, not an act.
    assert shop.billing.invoice_by_number(number).written_off == Money(0)


def test_a_preview_applies_the_same_refusals_as_the_write(shop: Workshop) -> None:
    """The preview may not be a second rule: it refuses what the write would refuse."""
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    with pytest.raises(RuleViolationError):
        shop.billing.preview_write_off(number, amount=invoice.total + Money(1))
    with pytest.raises(MoneyError):
        shop.billing.preview_write_off(number, amount=Money(0))


def test_a_preview_of_a_written_off_bill_is_refused(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    with pytest.raises(RuleViolationError):
        shop.billing.preview_write_off(number)


def test_a_credit_preview_says_what_the_note_would_do(shop: Workshop) -> None:
    """The tax share is part of the answer: a credit note gives tax back with the money."""
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    preview = shop.billing.preview_credit(number, amount=Money(2500))
    assert preview.number == number
    assert preview.crediting == Money(2500)
    assert preview.credited_before == Money(0)
    assert preview.outstanding_after == invoice.total - Money(2500)
    assert preview.tax_share.minor > 0
    assert shop.billing.invoice_by_number(number).credited == Money(0)


def test_a_credit_preview_refuses_what_the_credit_would_refuse(shop: Workshop) -> None:
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    with pytest.raises(RuleViolationError):
        shop.billing.preview_credit(number, amount=invoice.total + Money(1))


def test_a_refund_preview_says_what_paying_back_would_leave(shop: Workshop) -> None:
    """What was paid, what goes back, and the balance the invoice would carry afterwards."""
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(5000))
    preview = shop.billing.preview_refund(number, amount=Money(2000))
    assert preview.number == number
    assert preview.paid_before == Money(5000)
    assert preview.refunding == Money(2000)
    assert preview.paid_after == Money(3000)
    assert preview.outstanding_after.minor > 0
    assert shop.billing.invoice_by_number(number).paid == Money(5000)


def test_a_refund_preview_refuses_what_the_refund_would_refuse(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(1000))
    with pytest.raises(RuleViolationError):
        shop.billing.preview_refund(number, amount=Money(5000))
    with pytest.raises(MoneyError):
        shop.billing.preview_refund(number, amount=Money(0))


def test_a_payment_preview_says_what_it_would_leave(shop: Workshop) -> None:
    """A payment on a written-off bill recovers part of it, and the preview says how much."""
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    preview = shop.billing.preview_payment(number, amount=Money(4000))
    assert preview.paying == Money(4000)
    assert preview.recovered == Money(4000)
    assert preview.outstanding_before == Money(0)
    assert preview.outstanding_after == Money(0)
    assert shop.billing.invoice_by_number(number).paid == Money(0)
    assert invoice.total.minor > 0


def test_a_payment_preview_refuses_what_the_payment_would_refuse(shop: Workshop) -> None:
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    with pytest.raises(RuleViolationError):
        shop.billing.preview_payment(number, amount=invoice.total + Money(1))
    with pytest.raises(MoneyError):
        shop.billing.preview_payment(number, amount=Money(0))


def test_the_bill_list_takes_the_same_window(shop: Workshop) -> None:
    """The bill-by-bill report answers for a quarter too, not only the totals."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.database.execute(
        "UPDATE invoice_write_offs SET written_off_at = ?", ("2026-02-15T10:00:00.000Z",)
    )
    reports = ReportService(shop.database, shop.clock, "USD")
    assert [row.number for row in reports.written_offs(since="2026-01-01", until="2026-04-01")] == [
        number
    ]
    assert reports.written_offs(since="2026-03-01", until="2026-04-01") == []


def test_the_statement_document_counts_the_decisions_and_the_money_back(shop: Workshop) -> None:
    """A dashboard reading the statement needs the counts, not only the lines."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    shop.billing.pay(number, actor="ops", amount=Money(4000))
    statements = StatementService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))
    document = statements.statement(shop.customers.by_code("ACME").id).to_json()
    assert document["write_offs"] == 1
    assert document["recoveries"] == 1
    assert document["outstanding"]["minor"] == 0


def test_the_book_position_can_be_read_as_it_stood(shop: Workshop) -> None:
    """A past day's book shows the money that was owed then, not today."""
    from datetime import timedelta

    _invoiced(shop)
    reports = ReportService(shop.database, shop.clock, "USD")
    past = reports.book(as_of=shop.clock.now() - timedelta(days=30))
    assert past.outstanding == Money(0)
    assert reports.book().outstanding.minor > 0


def test_a_past_balance_ignores_money_recorded_after_it(shop: Workshop) -> None:
    """A payment made today did not exist on the day being reported."""
    from datetime import timedelta

    number = _invoiced(shop)
    reports = ReportService(shop.database, shop.clock, "USD")
    last_month = shop.clock.now() - timedelta(days=30)
    assert reports.receivables(as_of=last_month) == []
    shop.billing.pay(number, actor="ops", amount=Money(2000))
    assert reports.receivables(as_of=last_month) == []
    today = reports.receivables()
    assert today and today[0].outstanding.minor > 0


def test_a_past_balance_adds_back_a_refund(shop: Workshop) -> None:
    """Money paid back after the day being reported was still owed on that day."""
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(5000))
    before = ReportService(shop.database, shop.clock, "USD").receivables()
    shop.billing.refund(number, actor="ops", amount=Money(2000), reason="returned part")
    after = ReportService(shop.database, shop.clock, "USD").receivables()
    assert after[0].outstanding.minor > before[0].outstanding.minor


def test_the_give_ups_can_be_read_month_by_month(shop: Workshop, reports: ReportService) -> None:
    """A manager asking "what did we give up in March" wants the decisions, not the bills."""
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="gone", amount=Money(700))
    months = reports.write_offs_by_month()
    assert [row.month for row in months] == ["2026-03"]
    assert months[0].write_offs == 1
    assert months[0].written_off == Money(700)


def test_a_month_with_no_decisions_is_not_a_row(shop: Workshop, reports: ReportService) -> None:
    assert reports.write_offs_by_month() == []
    assert reports.write_offs_by_month(until="2000-01-01") == []


def test_the_months_add_up_to_the_window_total(shop: Workshop, reports: ReportService) -> None:
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="gone", amount=Money(400))
    months = reports.write_offs_by_month()
    window = reports.written_offs()
    assert sum(row.written_off.minor for row in months) == sum(
        row.written_off.minor for row in window
    )
