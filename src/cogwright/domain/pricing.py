"""Pricing: turning booked hours and fitted parts into one exact total.

This module is pure. It takes lines and rates and returns amounts; it touches no
database, reads no clock, and prints nothing, which is what makes the money rules
testable to the cent.

The order of operations is fixed and documented because every shop argues about it:

1. labour is the sum of hours at the rate captured on each line;
2. parts are the sum of quantity at the unit price captured on each line;
3. subtotal is labour plus parts;
4. the discount comes off the subtotal and may not exceed it;
5. warranty work is covered: the covered amount is what remains after the discount
   and the customer is charged nothing for it;
6. tax is charged on the chargeable amount only, never on the covered part;
7. the total is what the customer owes, tax included.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from cogwright.specs.enums import WarrantyOutcome
from cogwright.specs.errors import MoneyError, ValidationError
from cogwright.specs.money import Money
from cogwright.specs.records.billing import LabourLine, PartLine

#: Warranty work is free to the customer and absorbed by the shop.
COVERED_OUTCOMES = frozenset({WarrantyOutcome.IN_WARRANTY, WarrantyOutcome.GOODWILL})


@dataclass(frozen=True)
class PricedWork:
    """The amounts of one priced revision, in the order they were computed."""

    labour: Money
    parts: Money
    subtotal: Money
    discount: Money
    covered: Money
    tax: Money
    total: Money

    @property
    def currency(self) -> str:
        return self.total.currency

    def to_json(self) -> dict[str, object]:
        return {
            "labour": self.labour.to_json(),
            "parts": self.parts.to_json(),
            "subtotal": self.subtotal.to_json(),
            "discount": self.discount.to_json(),
            "covered": self.covered.to_json(),
            "tax": self.tax.to_json(),
            "total": self.total.to_json(),
        }


def labour_total(lines: list[LabourLine], currency: str) -> Money:
    """Hours at the rate recorded on each line."""
    total = Money.zero(currency)
    for line in lines:
        if line.rate.currency != currency:
            raise MoneyError(
                "labour lines must be in the quotation currency",
                expected=currency,
                found=line.rate.currency,
            )
        total = total + line.amount
    return total


def parts_total(lines: list[PartLine], currency: str) -> Money:
    """Quantity at the unit price recorded on each line."""
    total = Money.zero(currency)
    for line in lines:
        if line.unit_price.currency != currency:
            raise MoneyError(
                "part lines must be in the quotation currency",
                expected=currency,
                found=line.unit_price.currency,
            )
        total = total + line.amount
    return total


def price_work(
    *,
    currency: str,
    labour_lines: list[LabourLine],
    part_lines: list[PartLine],
    discount: Money,
    tax_rate_basis_points: int,
    warranty_outcome: WarrantyOutcome,
) -> PricedWork:
    """Price one revision of a job exactly."""
    if discount.currency != currency:
        raise MoneyError(
            "the discount must be in the quotation currency",
            expected=currency,
            found=discount.currency,
        )
    if isinstance(tax_rate_basis_points, bool) or not isinstance(tax_rate_basis_points, int):
        raise ValidationError("the tax rate is expressed in basis points as an integer")
    if tax_rate_basis_points < 0:
        raise ValidationError("a tax rate cannot be negative", rate=tax_rate_basis_points)

    labour = labour_total(labour_lines, currency)
    parts = parts_total(part_lines, currency)
    subtotal = labour + parts
    if discount.minor > subtotal.minor:
        raise MoneyError(
            "a discount cannot exceed the subtotal",
            discount=discount.render(),
            subtotal=subtotal.render(),
        )
    chargeable_before_tax = subtotal - discount
    covered = (
        chargeable_before_tax if warranty_outcome in COVERED_OUTCOMES else Money.zero(currency)
    )
    chargeable = chargeable_before_tax - covered
    tax = chargeable.scaled(Decimal(tax_rate_basis_points) / Decimal(10_000))
    return PricedWork(
        labour=labour,
        parts=parts,
        subtotal=subtotal,
        discount=discount,
        covered=covered,
        tax=tax,
        total=chargeable + tax,
    )


def covered_cost(*, part_lines: list[PartLine], currency: str) -> Money:
    """What warranty work costs the shop in parts, for the margin report."""
    total = Money.zero(currency)
    for line in part_lines:
        if line.unit_cost.currency != currency:
            raise MoneyError(
                "part costs must be in the report currency",
                expected=currency,
                found=line.unit_cost.currency,
            )
        total = total + line.cost
    return total
