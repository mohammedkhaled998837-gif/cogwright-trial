"""Billing persistence: the query paths the services and reports depend on."""

from __future__ import annotations

import pytest
from tests.factories import make_labour_line, make_part_line
from tests.workshop import Workshop

from cogwright.specs.enums import InvoiceState, QuotationState, RateClass
from cogwright.specs.errors import ConflictError, NotFoundError
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money
from cogwright.store.billing import (
    LabourLineRepository,
    PartLineRepository,
    QuotationRepository,
)
from cogwright.store.database import Database
from cogwright.store.invoicing import InvoiceRepository


@pytest.fixture
def shop(database: Database, clock: object, audit: object) -> Workshop:
    return Workshop(database, clock, audit)  # type: ignore[arg-type]


def test_labour_lines_are_listed_and_summed(shop: Workshop, database: Database) -> None:
    order_id = shop.diagnosed()
    lines = LabourLineRepository(database)
    with database.transaction():
        lines.add(make_labour_line(order_id, hours=Hours.parse("1.5"), rate=Money(4500)))
        lines.add(make_labour_line(order_id, hours=Hours.parse("0.5"), rate=Money(4500)))
    assert len(lines.list_for(order_id)) == 2
    assert lines.total_hundredths(order_id) == 200


def test_part_lines_are_listed(shop: Workshop, database: Database) -> None:
    order_id = shop.diagnosed()
    part_id = shop.part.id
    lines = PartLineRepository(database)
    with database.transaction():
        lines.add(make_part_line(order_id, part_id, quantity=2))
    assert [line.quantity for line in lines.list_for(order_id)] == [2]


def test_quotations_round_trip(shop: Workshop, database: Database) -> None:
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
    repository = QuotationRepository(database)
    assert repository.get(quotation.id) == quotation
    assert repository.latest(order_id) == quotation
    assert repository.open_for(order_id) == quotation
    assert repository.list_for(order_id) == [quotation]

    with database.transaction():
        saved = repository.save(
            quotation.__class__(**{**quotation.__dict__, "state": QuotationState.DECLINED})
        )
    assert saved.state is QuotationState.DECLINED
    assert repository.open_for(order_id) is None


def test_a_missing_quotation_is_not_found(database: Database) -> None:
    with pytest.raises(NotFoundError, match="no such quotation"):
        QuotationRepository(database).get("quo_01HF7YAT00000G40R40M30E209")


def test_invoices_round_trip(shop: Workshop, database: Database) -> None:
    order_id = shop.released()
    invoice = shop.billing.invoice(order_id, actor="ops")
    repository = InvoiceRepository(database)
    assert repository.get(invoice.id) == invoice
    assert repository.by_number(invoice.number) == invoice
    assert repository.for_work_order(order_id) == invoice
    assert repository.list(state=InvoiceState.ISSUED) == [invoice]
    assert repository.list() == [invoice]
    assert repository.for_work_order("wo_01HF7YAT00000G40R40M30E209") is None

    with database.transaction():
        voided = repository.save(
            invoice.__class__(**{**invoice.__dict__, "state": InvoiceState.VOID})
        )
    assert voided.state is InvoiceState.VOID


def test_a_missing_invoice_is_not_found(database: Database) -> None:
    repository = InvoiceRepository(database)
    with pytest.raises(NotFoundError, match="no such invoice"):
        repository.get("inv_01HF7YAT00000G40R40M30E209")
    with pytest.raises(NotFoundError, match="no such invoice"):
        repository.by_number("INV-2026-99999")


def test_a_duplicate_invoice_number_is_a_conflict(shop: Workshop, database: Database) -> None:
    order_id = shop.released()
    invoice = shop.billing.invoice(order_id, actor="ops")
    with pytest.raises(ConflictError, match="already exists"), database.transaction():
        InvoiceRepository(database).add(invoice)


def test_written_off_invoices_are_listed_with_what_was_given_up(
    shop: Workshop, database: Database
) -> None:
    """The store answers the write-off report: which bills, which account, how much."""
    from cogwright.store.reports_money import MoneyQueries

    order_id = shop.released()
    number = shop.billing.invoice(order_id, actor="ops").number
    shop.billing.write_off(number, actor="manager", reason="customer gone")
    rows = MoneyQueries(database).written_off_invoices()
    assert [row["number"] for row in rows] == [number]
    assert rows[0]["customer_code"] == "ACME"
    assert rows[0]["written_off_minor"] == rows[0]["total_minor"]
    assert rows[0]["outstanding_minor"] == 0


def test_the_invoice_list_takes_a_window(shop: Workshop, database: Database) -> None:
    """The store does the filtering, so a long history never lands in Python."""
    from cogwright.specs.enums import InvoiceState
    from cogwright.store.invoicing import InvoiceRepository

    number = shop.billing.invoice(shop.released(), actor="ops").number
    repository = InvoiceRepository(database)
    assert [row.number for row in repository.list(since="2000-01-01")] == [number]
    assert repository.list(until="2000-01-01") == []
    assert repository.list(state=InvoiceState.PAID) == []
    assert [row.number for row in repository.list(state=InvoiceState.ISSUED)] == [number]
