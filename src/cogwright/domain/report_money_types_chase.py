"""The shapes the chase, credit and overdue boards answer in."""

from __future__ import annotations

from dataclasses import dataclass

from cogwright.domain.report_types_base import _difference
from cogwright.specs.money import Money


@dataclass(frozen=True)
class ChasePeriod:
    """One stretch of chasing - a quarter or a year - added up from its months."""

    period: str
    notices: int
    invoices: int
    chased: Money


@dataclass(frozen=True)
class CreditPosition:
    """One account's open balance against the limit the shop gave it."""

    customer_code: str
    customer_name: str
    limit: Money
    open_balance: Money
    open_invoices: int

    headroom = _difference(
        "limit", "open_balance", "What the account may still owe before it is over its limit."
    )

    @property
    def over_limit(self) -> bool:
        """True when the account already owes more than it was allowed."""
        return self.open_balance.minor > self.limit.minor

    @property
    def used_share(self) -> float:
        """How much of the limit is in use, as a percentage rounded to one decimal.

        A limit of zero is a limit the shop has closed, so every account on it counts as full
        rather than dividing by nothing: a zero limit with money open is the worst case, not
        an undefined one.
        """
        if self.limit.minor == 0:
            return 100.0 if self.open_balance.minor > 0 else 0.0
        return round(100 * self.open_balance.minor / self.limit.minor, 1)


@dataclass(frozen=True)
class CreditBand:
    """The accounts that sit in one stretch of their limit, added up.

    A band is what a manager scans: how many accounts are already over, how many are close,
    and how much of the shop's exposure sits in each. The limits and the balances are summed
    so the bands add up to the credit report they were read from.
    """

    band: str
    accounts: int
    limit: Money
    open_balance: Money
    headroom: Money


@dataclass(frozen=True)
class ChaseMonth:
    """One month of chasing: how many notices went out and about how much money."""

    month: str
    notices: int
    invoices: int
    chased: Money


@dataclass(frozen=True)
class OverdueCustomer:
    """One account's overdue book: how many bills, how much, and how late the oldest is."""

    customer_code: str
    customer_name: str
    invoices: int
    due: Money
    oldest_due_at: str


@dataclass(frozen=True)
class ChaseSite:
    """One site's chasing: notices sent, bills they were about, and when the last went."""

    customer_code: str
    site_code: str
    site_name: str
    notices: int
    invoices: int
    chased: Money
    last_chased_at: str


@dataclass(frozen=True)
class OverdueSite:
    """One site's overdue book: how many bills, how much, and how late the oldest is."""

    customer_code: str
    site_code: str
    site_name: str
    invoices: int
    due: Money
    oldest_due_at: str


@dataclass(frozen=True)
class OverdueStep:
    """One rung of the notice ladder: how many bills sit on it, and how much they owe."""

    step: str
    invoices: int
    due: Money
    oldest_days: int


@dataclass(frozen=True)
class ChaseCustomer:
    """One account's chasing: how many notices, about how many bills, and when the last went."""

    customer_code: str
    customer_name: str
    notices: int
    invoices: int
    chased: Money
    last_chased_at: str
