"""The shapes the cash reports answer in: what came in, and when it landed."""

from __future__ import annotations

from dataclasses import dataclass

from cogwright.specs.money import Money


@dataclass(frozen=True)
class CashMonth:
    """One calendar month of money actually moving: taken in, given back, and the net."""

    month: str
    receipts: int
    received: Money
    refunds: int
    refunded: Money
    net: Money


@dataclass(frozen=True)
class CashCustomerRow:
    """One account's cash in one month: what it paid, what it was given back."""

    month: str
    customer_code: str
    receipts: int
    received: Money
    refunds: int
    refunded: Money
    net: Money


@dataclass(frozen=True)
class CashDay:
    """One day's takings: what came in, what went back, and the net."""

    day: str
    receipts: int
    received: Money
    refunds: int
    refunded: Money
    net: Money


@dataclass(frozen=True)
class CashWeek:
    """One week of the till, named by the Monday it starts on."""

    week: str
    receipts: int
    received: Money
    refunds: int
    refunded: Money
    net: Money


@dataclass(frozen=True)
class CashSiteRow:
    """One site's cash in one month: what was paid on it, what was given back."""

    month: str
    site_code: str
    site_name: str
    receipts: int
    received: Money
    refunds: int
    refunded: Money
    net: Money
    customer_code: str = ""


@dataclass(frozen=True)
class CashTotals:
    """Every month of a cash window added up, for the line under the table."""

    months: int
    receipts: int
    received: Money
    refunds: int
    refunded: Money
    net: Money
