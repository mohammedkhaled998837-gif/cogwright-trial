"""Catalogue and billing records refuse impossible amounts before they are stored."""

from __future__ import annotations

import pytest

from cogwright.specs.enums import InvoiceState, PartClass, QuotationState, RateClass
from cogwright.specs.errors import MoneyError, ValidationError
from cogwright.specs.hours import Hours
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import (
    INVOICE_PREFIX,
    QUOTATION_PREFIX,
    Invoice,
    Quotation,
)
from cogwright.specs.records.catalogue import LabourRate
from tests.factories import make_labour_line, make_part, make_part_line


def test_part_round_trips_with_its_margin() -> None:
    part = make_part()
    assert part.margin == Money(850)
    payload = part.to_json()
    assert payload["unit_price"] == {"minor": 2100, "currency": "USD", "rendered": "21.00"}
    assert payload["part_class"] == "bearing"


def test_part_sku_must_be_uppercase() -> None:
    with pytest.raises(ValidationError, match="sku"):
        make_part(sku="brg-6205")


def test_part_cost_and_price_must_share_a_currency() -> None:
    with pytest.raises(MoneyError, match="same currency"):
        make_part(unit_cost=Money(1250, "EUR"))


def test_part_stock_must_be_a_non_negative_integer() -> None:
    with pytest.raises(ValidationError, match="stock_on_hand"):
        make_part(stock_on_hand=-1)
    with pytest.raises(ValidationError, match="reorder_point"):
        make_part(reorder_point=True)


def test_a_part_cannot_supersede_itself() -> None:
    part = make_part()
    with pytest.raises(ValidationError, match="supersede itself"):
        make_part(id=part.id, superseded_by=part.id)


def test_a_labour_rate_cannot_be_negative() -> None:
    with pytest.raises(MoneyError, match="must not be negative"):
        LabourRate(rate_class=RateClass.STANDARD, hourly_rate=Money(-1))


def test_labour_line_amount_is_hours_at_the_rate() -> None:
    line = make_labour_line("wo_01HF7YAT00000G40R40M30E209")
    assert line.amount == Money(5625)
    assert line.to_json()["amount"]["rendered"] == "56.25"


def test_labour_line_refuses_zero_hours() -> None:
    with pytest.raises(ValidationError, match="positive duration"):
        make_labour_line("wo_01HF7YAT00000G40R40M30E209", hours=Hours.zero())


def test_part_line_amount_and_cost_multiply_by_quantity() -> None:
    line = make_part_line(
        "wo_01HF7YAT00000G40R40M30E209", "part_01HF7YAT00000G40R40M30E209", quantity=3
    )
    assert line.amount == Money(6300)
    assert line.cost == Money(3750)


def test_part_line_refuses_a_zero_quantity() -> None:
    with pytest.raises(ValidationError, match="at least one"):
        make_part_line(
            "wo_01HF7YAT00000G40R40M30E209", "part_01HF7YAT00000G40R40M30E209", quantity=0
        )


def test_a_quotation_re_checks_its_arithmetic() -> None:
    with pytest.raises(MoneyError, match="subtotal must equal"):
        _quotation(subtotal=Money(100))
    with pytest.raises(MoneyError, match="discount cannot exceed"):
        _quotation(discount=Money(700))
    with pytest.raises(MoneyError, match="total must equal"):
        _quotation(total=Money(1))


def test_a_quotation_reports_the_chargeable_amount() -> None:
    quotation = _quotation()
    assert quotation.chargeable == Money(500)
    assert quotation.currency == "USD"


def test_a_quotation_revision_starts_at_one() -> None:
    with pytest.raises(ValidationError, match="revision"):
        _quotation(revision=0)


def test_an_invoice_re_checks_its_arithmetic() -> None:
    with pytest.raises(MoneyError, match="total must equal"):
        _invoice(total=Money(999))
    with pytest.raises(MoneyError, match="cannot exceed the invoice total"):
        _invoice(paid=Money(100_000))
    with pytest.raises(ValidationError, match="invoice numbers"):
        _invoice(number="1234")


def test_an_invoice_reports_what_is_outstanding() -> None:
    invoice = _invoice(paid=Money(400))
    assert invoice.outstanding == Money(560)
    assert invoice.to_json()["outstanding"]["rendered"] == "5.60"


def _quotation(**overrides: object) -> Quotation:
    fields: dict[str, object] = {
        "id": new_id(QUOTATION_PREFIX),
        "work_order_id": "wo_01HF7YAT00000G40R40M30E209",
        "revision": 1,
        "state": QuotationState.ISSUED,
        "labour": Money(400),
        "parts": Money(200),
        "subtotal": Money(600),
        "discount": Money(100),
        "tax": Money(72),
        "total": Money(572),
        "covered": Money(0),
        "tax_rate_basis_points": 1450,
        "created_at": "2026-03-04T05:06:07.890Z",
        "updated_at": "2026-03-04T05:06:07.890Z",
    }
    fields.update(overrides)
    return Quotation(**fields)  # type: ignore[arg-type]


def _invoice(**overrides: object) -> Invoice:
    fields: dict[str, object] = {
        "id": new_id(INVOICE_PREFIX),
        "number": "INV-2026-00001",
        "work_order_id": "wo_01HF7YAT00000G40R40M30E209",
        "quotation_id": "quo_01HF7YAT00000G40R40M30E209",
        "state": InvoiceState.ISSUED,
        "subtotal": Money(900),
        "tax": Money(60),
        "total": Money(960),
        "paid": Money(0),
        "created_at": "2026-03-04T05:06:07.890Z",
        "updated_at": "2026-03-04T05:06:07.890Z",
    }
    fields.update(overrides)
    return Invoice(**fields)  # type: ignore[arg-type]


def test_a_part_class_is_required() -> None:
    with pytest.raises(ValidationError):
        make_part(part_class="bearing")
    assert PartClass.BEARING.value == "bearing"
