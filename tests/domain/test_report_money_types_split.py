"""The money shapes are three modules now: the close side and the chase side are their own."""

from __future__ import annotations

from cogwright.domain.report_money_types_chase import ChaseSite, CreditPosition, OverdueSite
from cogwright.domain.report_money_types_close import CloseMonth, RefundRow, TaxPeriod
from cogwright.specs.money import Money


def test_a_close_month_keeps_billed_and_taken_apart() -> None:
    row = CloseMonth(
        month="2026-03",
        bills=2,
        invoiced=Money(20000, "USD"),
        received=Money(15000, "USD"),
        refunds=0,
        refunded=Money.zero("USD"),
        write_offs=0,
        written_off=Money.zero("USD"),
        recoveries=0,
        recovered=Money.zero("USD"),
    )
    assert row.invoiced == Money(20000, "USD")
    assert row.net == Money(20000, "USD")


def test_a_tax_period_keeps_the_credit_beside_the_charge() -> None:
    row = TaxPeriod(
        period="2026-Q1",
        invoices=1,
        charged=Money(1588, "USD"),
        notes=1,
        credited=Money(127, "USD"),
    )
    assert row.net == Money(1461, "USD")


def test_a_refund_row_names_the_reason() -> None:
    row = RefundRow(
        when="2026-03-04",
        invoice_number="INV-2026-00001",
        customer_code="ACME",
        amount=Money(500, "USD"),
        reason="returned",
        actor="ops",
    )
    assert row.reason == "returned"


def test_a_credit_position_keeps_the_headroom() -> None:
    row = CreditPosition(
        customer_code="ACME",
        customer_name="Acme Water",
        limit=Money(100000, "USD"),
        open_balance=Money(12538, "USD"),
        open_invoices=1,
    )
    assert row.headroom == Money(87462, "USD")
    assert row.over_limit is False


def test_a_chase_site_line_names_the_site() -> None:
    row = ChaseSite(
        customer_code="ACME",
        site_code="MAIN",
        site_name="Main works",
        notices=2,
        invoices=1,
        chased=Money(12538, "USD"),
        last_chased_at="2026-03-04",
    )
    assert row.notices == 2


def test_an_overdue_site_line_carries_the_oldest_due_date() -> None:
    row = OverdueSite(
        customer_code="ACME",
        site_code="MAIN",
        site_name="Main works",
        invoices=1,
        due=Money(12538, "USD"),
        oldest_due_at="2026-02-01",
    )
    assert row.oldest_due_at == "2026-02-01"
