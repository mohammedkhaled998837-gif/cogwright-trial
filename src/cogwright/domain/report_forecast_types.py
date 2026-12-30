"""The shapes the forecast and the reminder answer in.

Kept together because they are the two reads that look forward: one says what money is coming and
when, the other says which bills are already late, and both are read by an owner on a Monday.
"""

from __future__ import annotations

from dataclasses import dataclass

from cogwright.specs.money import Money


@dataclass(frozen=True)
class ForecastAccount:
    """Money due to arrive from one account over the forecast window."""

    customer_code: str
    customer_name: str
    currency: str
    invoices: int
    due: Money


@dataclass(frozen=True)
class ReminderBill:
    """One bill an account has let go past its due date."""

    number: str
    due_at: str
    outstanding: Money


@dataclass(frozen=True)
class ForecastWeek:
    """Money due to arrive in one week, in one currency."""

    week: str
    currency: str
    invoices: int
    due: Money


@dataclass(frozen=True)
class ForecastSite:
    """Money due to arrive from one site over the forecast window."""

    site_code: str
    customer_code: str
    currency: str
    invoices: int
    due: Money
