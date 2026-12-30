"""Pricing is exact to the cent, and the order of operations is the documented one."""

from __future__ import annotations

from decimal import Decimal

import pytest
from tests.factories import make_labour_line, make_part_line

from cogwright.domain.pricing import PricedWork, covered_cost, labour_total, parts_total, price_work
from cogwright.specs.enums import WarrantyOutcome
from cogwright.specs.errors import MoneyError, ValidationError
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money

ORDER = "wo_01HF7YAT00000G40R40M30E209"
PART = "part_01HF7YAT00000G40R40M30E209"


def test_labour_is_hours_at_the_captured_rate() -> None:
    lines = [make_labour_line(ORDER, hours=Hours.parse("1.25"), rate=Money(4500))]
    assert labour_total(lines, "USD") == Money(5625)


def test_labour_rounds_half_up_at_the_minor_unit() -> None:
    lines = [make_labour_line(ORDER, hours=Hours.parse("0.75"), rate=Money(3333))]
    # 0.75 x 33.33 = 24.9975 -> 25.00
    assert labour_total(lines, "USD") == Money(2500)


def test_parts_are_quantity_at_the_captured_price() -> None:
    lines = [make_part_line(ORDER, PART, quantity=3, unit_price=Money(1250))]
    assert parts_total(lines, "USD") == Money(3750)


def test_pricing_without_warranty_charges_the_customer() -> None:
    priced = price_work(
        currency="USD",
        labour_lines=[make_labour_line(ORDER)],
        part_lines=[make_part_line(ORDER, PART)],
        discount=Money(1000),
        tax_rate_basis_points=1450,
        warranty_outcome=WarrantyOutcome.OUT_OF_WARRANTY,
    )
    assert priced.labour == Money(5625)
    assert priced.parts == Money(4200)
    assert priced.subtotal == Money(9825)
    assert priced.discount == Money(1000)
    assert priced.covered == Money(0)
    # 88.25 chargeable x 14.5% = 12.79625 -> 12.80 by half-up rounding at the cent
    assert priced.tax == Money(1280)
    assert priced.total == Money(10105)


def test_pricing_under_warranty_covers_the_work_and_charges_nothing() -> None:
    priced = price_work(
        currency="USD",
        labour_lines=[make_labour_line(ORDER)],
        part_lines=[make_part_line(ORDER, PART)],
        discount=Money(0),
        tax_rate_basis_points=1450,
        warranty_outcome=WarrantyOutcome.IN_WARRANTY,
    )
    assert priced.covered == Money(9825)
    assert priced.tax == Money(0)
    assert priced.total == Money(0)


def test_goodwill_is_treated_like_warranty() -> None:
    priced = price_work(
        currency="USD",
        labour_lines=[],
        part_lines=[make_part_line(ORDER, PART)],
        discount=Money(200),
        tax_rate_basis_points=0,
        warranty_outcome=WarrantyOutcome.GOODWILL,
    )
    assert priced.covered == Money(4000)
    assert priced.total == Money(0)


def test_tax_is_charged_on_the_chargeable_amount_only() -> None:
    priced = price_work(
        currency="USD",
        labour_lines=[],
        part_lines=[make_part_line(ORDER, PART, quantity=1, unit_price=Money(10000))],
        discount=Money(2500),
        tax_rate_basis_points=2000,
        warranty_outcome=WarrantyOutcome.OUT_OF_WARRANTY,
    )
    assert priced.subtotal == Money(10000)
    assert priced.covered == Money(0)
    assert priced.tax == Money(1500)
    assert priced.total == Money(9000)


def test_a_discount_above_the_subtotal_is_refused() -> None:
    with pytest.raises(MoneyError, match="discount cannot exceed"):
        price_work(
            currency="USD",
            labour_lines=[],
            part_lines=[make_part_line(ORDER, PART, quantity=1, unit_price=Money(100))],
            discount=Money(101),
            tax_rate_basis_points=0,
            warranty_outcome=WarrantyOutcome.OUT_OF_WARRANTY,
        )


def test_a_foreign_currency_discount_is_refused() -> None:
    with pytest.raises(MoneyError, match="quotation currency"):
        price_work(
            currency="USD",
            labour_lines=[],
            part_lines=[],
            discount=Money(0, "EUR"),
            tax_rate_basis_points=0,
            warranty_outcome=WarrantyOutcome.OUT_OF_WARRANTY,
        )


def test_a_negative_or_fractional_tax_rate_is_refused() -> None:
    with pytest.raises(ValidationError, match="cannot be negative"):
        price_work(
            currency="USD",
            labour_lines=[],
            part_lines=[],
            discount=Money(0),
            tax_rate_basis_points=-1,
            warranty_outcome=WarrantyOutcome.OUT_OF_WARRANTY,
        )
    with pytest.raises(ValidationError, match="basis points"):
        price_work(
            currency="USD",
            labour_lines=[],
            part_lines=[],
            discount=Money(0),
            tax_rate_basis_points=14.5,  # type: ignore[arg-type]
            warranty_outcome=WarrantyOutcome.OUT_OF_WARRANTY,
        )


def test_labour_lines_in_another_currency_are_refused() -> None:
    lines = [make_labour_line(ORDER, rate=Money(4500, "EUR"))]
    with pytest.raises(MoneyError, match="quotation currency"):
        labour_total(lines, "USD")


def test_part_lines_in_another_currency_are_refused() -> None:
    lines = [
        make_part_line(ORDER, PART, unit_price=Money(2100, "EUR"), unit_cost=Money(1250, "EUR"))
    ]
    with pytest.raises(MoneyError, match="quotation currency"):
        parts_total(lines, "USD")


def test_covered_cost_reports_what_the_shop_absorbed() -> None:
    lines = [make_part_line(ORDER, PART, quantity=2)]
    assert covered_cost(part_lines=lines, currency="USD") == Money(2500)
    with pytest.raises(MoneyError, match="report currency"):
        covered_cost(
            part_lines=[
                make_part_line(
                    ORDER, PART, unit_price=Money(2100, "EUR"), unit_cost=Money(1250, "EUR")
                )
            ],
            currency="USD",
        )


def test_priced_work_serialises_every_amount() -> None:
    priced = PricedWork(
        labour=Money(100),
        parts=Money(200),
        subtotal=Money(300),
        discount=Money(0),
        covered=Money(0),
        tax=Money(30),
        total=Money(330),
    )
    payload = priced.to_json()
    assert payload["total"] == {"minor": 330, "currency": "USD", "rendered": "3.30"}
    assert priced.currency == "USD"


def test_tax_rounds_half_up_exactly() -> None:
    priced = price_work(
        currency="USD",
        labour_lines=[],
        part_lines=[make_part_line(ORDER, PART, quantity=1, unit_price=Money(333))],
        discount=Money(0),
        tax_rate_basis_points=1450,
        warranty_outcome=WarrantyOutcome.OUT_OF_WARRANTY,
    )
    # 3.33 x 14.5% = 0.48285 -> 0.48
    assert priced.tax == Money(48)
    assert Decimal("0.48285").quantize(Decimal("0.01")) == Decimal("0.48")
