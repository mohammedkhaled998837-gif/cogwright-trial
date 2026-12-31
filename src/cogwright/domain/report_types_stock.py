"""The shapes the stock, margin and warranty boards answer in."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from cogwright.domain.report_types_base import _Margined
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money


@dataclass(frozen=True)
class MarginRow:
    sku: str
    name: str
    quantity: int
    revenue: Money
    cost: Money
    margin: Money


@dataclass(frozen=True)
class ClassMarginRow(_Margined):
    """One part class, and what fitting its parts earned over the window."""

    part_class: str
    parts: int
    quantity: int
    revenue: Money
    cost: Money
    margin: Money


@dataclass(frozen=True)
class ClassStockRow:
    """One part class on the shelf: how much of it, and what it ties up in cash."""

    part_class: str
    parts: int
    units: int
    value: Money
    low_parts: int

    @property
    def average_unit_cost(self) -> Money:
        """What one unit in this class cost on average, rounded to the minor unit.

        A class with nothing on the shelf has no average rather than a divide by zero: an
        empty shelf is a fact, and a made-up zero would read as a part that cost nothing.
        """
        if self.units == 0:
            return Money(0, self.value.currency)
        return Money(round(self.value.minor / self.units), self.value.currency)


@dataclass(frozen=True)
class LabourSummary:
    lines: int
    hours: float
    value: Money


@dataclass(frozen=True)
class StockRow:
    sku: str
    name: str
    part_class: str
    stock_on_hand: int
    reorder_point: int
    value: Money
    below_reorder: bool


@dataclass(frozen=True)
class WarrantyMonth:
    month: str
    quotations: int
    covered: Money


@dataclass(frozen=True)
class CustomerWarranty:
    """One account's covered work: how many quotations absorbed something, and how much."""

    customer_code: str
    customer_name: str
    quotations: int
    covered: Money


@dataclass(frozen=True)
class SiteRevenue:
    """One site's trading in a window: bills, what was charged, paid and still owed."""

    customer_code: str
    site_code: str
    site_name: str
    invoices: int
    invoiced: Money
    paid: Money
    outstanding: Money


@dataclass(frozen=True)
class RevenueRow:
    customer_code: str
    customer_name: str
    invoices: int
    invoiced: Money
    paid: Money
    outstanding: Money


@dataclass(frozen=True)
class StockCountRow:
    """One physical count, and the difference it found."""

    sku: str
    name: str
    shelf_before: int
    counted: int
    variance: int
    reason: str
    actor: str
    counted_at: str


@dataclass(frozen=True)
class MaintenanceRow:
    serial_number: str
    tag: str
    customer_code: str
    running: Hours
    due_at: Hours
    remaining: Hours


@dataclass(frozen=True)
class ModelMaintenance:
    """One machine model coming due for a service: how many units, and the soonest hours left."""

    manufacturer: str
    model_code: str
    units: int
    soonest_remaining: Hours


@dataclass(frozen=True)
class SiteMaintenance:
    """One site's units coming due for a service: how many, and the soonest hours left."""

    customer_code: str
    site_code: str
    units: int
    soonest_remaining: Hours

    def to_json(self) -> dict[str, Any]:
        return {
            "customer": self.customer_code,
            "site": self.site_code,
            "units": self.units,
            "soonest_remaining": self.soonest_remaining.to_json(),
        }


@dataclass(frozen=True)
class JobMarginRow:
    number: str
    state: str
    customer_code: str
    labour: Money
    parts: Money
    parts_cost: Money
    adjustment_minor: int = 0

    @property
    def margin(self) -> Money:
        """Work less parts cost, adjusted for the billed terms and credit notes."""
        return Money(
            minor=self.labour.minor
            + self.parts.minor
            - self.parts_cost.minor
            + self.adjustment_minor,
            currency=self.labour.currency,
        )


@dataclass(frozen=True)
class ClassVariance:
    """One part class, and what the physical counts found missing or extra on it."""

    part_class: str
    counts: int
    variances: int
    units_lost: int
    short: int
    over: int


@dataclass(frozen=True)
class SiteQuotes:
    """The quotations waiting on a decision at one site, and the soonest one to lapse."""

    customer_code: str
    site_code: str
    site_name: str
    quotations: int
    value: Money
    soonest_expires_at: str


@dataclass(frozen=True)
class CustomerQuotes:
    """One account's open quotations: how many are waiting, what they are worth, and until when."""

    customer_code: str
    customer_name: str
    quotations: int
    value: Money
    soonest_expires_at: str

    def to_json(self) -> dict[str, Any]:
        return {
            "customer": self.customer_code,
            "name": self.customer_name,
            "quotations": self.quotations,
            "value": self.value.to_json(),
            "soonest_expires_at": self.soonest_expires_at,
        }


@dataclass(frozen=True)
class CustomerMargin:
    """One account's work: how many jobs, and what they earned before overhead."""

    customer_code: str
    customer_name: str
    jobs: int
    labour: Money
    parts: Money
    parts_cost: Money
    adjustment_minor: int = 0

    @property
    def margin(self) -> Money:
        """What the account's work made before overhead."""
        return Money(
            minor=self.labour.minor
            + self.parts.minor
            - self.parts_cost.minor
            + self.adjustment_minor,
            currency=self.labour.currency,
        )


@dataclass(frozen=True)
class QuotationRow:
    work_order: str
    revision: int
    state: str
    customer_code: str
    total: Money
    expires_at: str


@dataclass(frozen=True)
class OverdueRow:
    number: str
    due_at: str
    due: Money
