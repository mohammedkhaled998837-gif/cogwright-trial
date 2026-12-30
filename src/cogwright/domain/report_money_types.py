"""The shapes the money reports answer in.

Kept apart from the operational shapes because a balance and a job count are read by different
people for different reasons, and because the money types all share one idea: a figure is
either a position or a movement, and the two are never added together.
"""

from __future__ import annotations

from dataclasses import dataclass

from cogwright.domain.report_cash_types import (
    CashCustomerRow,
    CashDay,
    CashMonth,
    CashSiteRow,
    CashTotals,
    CashWeek,
)
from cogwright.domain.report_credit_types import (
    CreditAccount,
    CreditNoteRow,
    CreditReason,
)
from cogwright.domain.report_money_types_chase import (
    ChaseCustomer,
    ChaseMonth,
    ChasePeriod,
    ChaseSite,
    CreditBand,
    CreditPosition,
    OverdueCustomer,
    OverdueSite,
)
from cogwright.domain.report_money_types_close import (
    CloseMonth,
    ClosePeriod,
    CloseSite,
    QuoteMonth,
    RefundCustomerTotal,
    RefundMonth,
    RefundReasonQuarter,
    RefundReasonTotal,
    RefundRow,
    RefundSiteTotal,
    TaxCustomer,
    TaxPeriod,
)
from cogwright.domain.report_types_base import _difference
from cogwright.domain.report_writeoff_types import (
    WriteOffMonth,
    WriteOffNetRow,
    WriteOffSite,
    WrittenOffBucket,
    WrittenOffRow,
    WrittenOffTotal,
    _Netted,
)
from cogwright.specs.money import Money

__all__ = [
    "BookMonth",
    "BookPeriod",
    "BookRow",
    "BookSiteRow",
    "BookSummary",
    "CashCustomerRow",
    "CashDay",
    "CashMonth",
    "CashSiteRow",
    "CashTotals",
    "CashWeek",
    "ChaseCustomer",
    "ChaseMonth",
    "ChasePeriod",
    "ChaseSite",
    "CloseMonth",
    "ClosePeriod",
    "CloseSite",
    "CreditAccount",
    "CreditBand",
    "CreditNoteRow",
    "CreditPosition",
    "CreditReason",
    "CustomerAgingRow",
    "OverdueCustomer",
    "OverdueSite",
    "QuoteMonth",
    "RecoveryBucket",
    "RecoveryMonth",
    "RecoverySite",
    "RecoveryTotal",
    "RefundCustomerTotal",
    "RefundMonth",
    "RefundReasonQuarter",
    "RefundReasonTotal",
    "RefundRow",
    "RefundSiteTotal",
    "RevenueMonth",
    "RevenuePeriod",
    "SiteAgingRow",
    "TaxCustomer",
    "TaxPeriod",
    "WriteOffMonth",
    "WriteOffNetRow",
    "WriteOffSite",
    "WrittenOffBucket",
    "WrittenOffRow",
    "WrittenOffTotal",
    "_Netted",
    "_difference",
]


@dataclass(frozen=True)
class BookRow(_Netted):
    """One account's line in the money book."""

    customer_code: str
    invoices: int
    outstanding: Money
    write_offs: int
    written_off: Money
    recoveries: int
    recovered: Money


@dataclass(frozen=True)
class BookSiteRow(_Netted):
    """One site's line in the money book: owed today, given up and recovered in a window."""

    customer_code: str
    site_code: str
    site_name: str
    invoices: int
    outstanding: Money
    write_offs: int
    written_off: Money
    recoveries: int
    recovered: Money


@dataclass(frozen=True)
class BookSummary(_Netted):
    """The money book in one screen: what is owed, what was given up, what came back."""

    currency: str
    outstanding: Money
    invoices: int
    written_off: Money
    write_offs: int
    recovered: Money
    recoveries: int


@dataclass(frozen=True)
class BookMonth:
    """One month of the money book: what was given up, what came back, and the net.

    Both sides are the shop's own decisions and their reversals, so a month that cost the shop
    money reads as a positive net and a month where the money came back reads as a negative
    one - the same sign the per-account book uses.
    """

    month: str
    write_offs: int
    written_off: Money
    recoveries: int
    recovered: Money

    net = _difference(
        "written_off", "recovered", "What the month cost the shop after the money that came back."
    )

    def to_json(self) -> dict[str, object]:
        return {
            "month": self.month,
            "write_offs": self.write_offs,
            "written_off": self.written_off.to_json(),
            "recoveries": self.recoveries,
            "recovered": self.recovered.to_json(),
            "net": self.net.to_json(),
        }


@dataclass(frozen=True)
class RecoveryBucket:
    """Money that came back, by how late the bill was when it came back."""

    bucket: str
    recoveries: int
    recovered: Money


@dataclass(frozen=True)
class BookPeriod(_Netted):
    """One stretch of the money book - a quarter or a year - added up from its months."""

    period: str
    write_offs: int
    written_off: Money
    recoveries: int
    recovered: Money


@dataclass(frozen=True)
class CustomerAgingRow:
    """One account's debt, spread over the ageing buckets."""

    customer_code: str
    customer_name: str
    current: Money
    b1_30: Money
    b31_60: Money
    b61_90: Money
    b90_plus: Money

    @property
    def total(self) -> Money:
        """Everything the account owes, whatever bucket it sits in."""
        total = (
            self.current.minor
            + self.b1_30.minor
            + self.b31_60.minor
            + self.b61_90.minor
            + self.b90_plus.minor
        )
        return Money(total, self.current.currency)

    def bucket(self, name: str) -> Money:
        """The figure for one bucket name, for a caller walking the board."""
        return {
            "current": self.current,
            "1-30": self.b1_30,
            "31-60": self.b31_60,
            "61-90": self.b61_90,
            "90+": self.b90_plus,
        }[name]


@dataclass(frozen=True)
class SiteAgingRow:
    """One site's debt, spread over the same ageing buckets the account board uses."""

    customer_code: str
    site_code: str
    site_name: str
    invoices: int
    current: Money
    b1_30: Money
    b31_60: Money
    b61_90: Money
    b90_plus: Money

    @property
    def total(self) -> Money:
        """Everything the site owes, whatever bucket it sits in."""
        total = (
            self.current.minor
            + self.b1_30.minor
            + self.b31_60.minor
            + self.b61_90.minor
            + self.b90_plus.minor
        )
        return Money(total, self.current.currency)


@dataclass(frozen=True)
class RevenueMonth:
    """One month of trading: what was billed, and how much of it was tax."""

    month: str
    invoices: int
    invoiced: Money
    tax: Money

    net_of_tax = _difference("invoiced", "tax", "What the month earned before tax was added.")


@dataclass(frozen=True)
class RecoveryMonth:
    """One month of money coming back after the shop had given up on it."""

    month: str
    recoveries: int
    recovered: Money


@dataclass(frozen=True)
class RecoveryTotal:
    """Money that came back after the shop had given up on it, for one account."""

    customer_code: str
    recoveries: int
    recovered: Money
    last_recovered_at: str


@dataclass(frozen=True)
class RecoverySite:
    """One site's recoveries: how many, how much, and when the last one landed."""

    customer_code: str
    site_code: str
    site_name: str
    recoveries: int
    recovered: Money
    last_recovered_at: str


@dataclass(frozen=True)
class RevenuePeriod:
    """One stretch of trading - a month, a quarter or a year - and what it billed.

    The label is the one a person says out loud: `2026-Q1` for a quarter, `2026` for a year.
    A report is read by somebody deciding what to do next, so the label has to be readable
    without a lookup table.
    """

    period: str
    invoices: int
    invoiced: Money
    tax: Money

    net_of_tax = _difference("invoiced", "tax", "What the period earned before tax was added.")
