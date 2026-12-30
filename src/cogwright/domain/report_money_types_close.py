"""The shapes the close, tax and refund reports answer in."""

from __future__ import annotations

from dataclasses import dataclass

from cogwright.domain.report_types_base import _difference
from cogwright.specs.money import Money


@dataclass(frozen=True)
class CloseMonth:
    """One month of the period close: billed, taken, given back, let off and recovered.

    A month is the unit a shop actually closes, and every figure here is read from the month
    report that owns it, so the close and the reports behind it can never disagree. The net
    is what the month left the shop: what it billed, less what it refunded and wrote off,
    plus what came back.
    """

    month: str
    bills: int
    invoiced: Money
    received: Money
    refunds: int
    refunded: Money
    write_offs: int
    written_off: Money
    recoveries: int
    recovered: Money

    @property
    def net(self) -> Money:
        """What the month was worth to the shop after refunds, write-offs and recoveries."""
        total = (
            self.invoiced.minor
            - self.refunded.minor
            - self.written_off.minor
            + self.recovered.minor
        )
        return Money(total, self.invoiced.currency)


@dataclass(frozen=True)
class ClosePeriod:
    """One stretch of the period close - a quarter or a year - added up from its months."""

    period: str
    bills: int
    invoiced: Money
    received: Money
    refunds: int
    refunded: Money
    write_offs: int
    written_off: Money
    recoveries: int
    recovered: Money

    @property
    def net(self) -> Money:
        """What the period left the shop after refunds, write-offs and recoveries."""
        total = (
            self.invoiced.minor
            - self.refunded.minor
            - self.written_off.minor
            + self.recovered.minor
        )
        return Money(total, self.invoiced.currency)


@dataclass(frozen=True)
class CloseSite:
    """One site's period close: billed, taken, given back, let off and recovered."""

    customer_code: str
    site_code: str
    site_name: str
    bills: int
    invoiced: Money
    received: Money
    refunded: Money
    written_off: Money
    recovered: Money

    @property
    def net(self) -> Money:
        """What the site was worth to the shop after refunds, write-offs and recoveries."""
        total = (
            self.invoiced.minor
            - self.refunded.minor
            - self.written_off.minor
            + self.recovered.minor
        )
        return Money(total, self.invoiced.currency)


@dataclass(frozen=True)
class QuoteMonth:
    """One month of quotations: what the shop priced, and what came back as work.

    A shop that prices ten thousand and wins a hundred is running a different business from
    one that prices ten thousand and wins eight, and the two look the same on a revenue line
    three months later. Declined is counted apart from open, because a quote still waiting is
    not a loss yet.
    """

    month: str
    quotations: int
    quoted: Money
    accepted: int
    won: Money
    declined: int

    @property
    def win_rate(self) -> float:
        """The share of decided quotations that were accepted, as a fraction of one."""
        decided = self.accepted + self.declined
        if decided == 0:
            return 0.0
        return self.accepted / decided


@dataclass(frozen=True)
class QuotePeriod:
    """One stretch of pricing - a quarter or a year - added up from its months."""

    period: str
    quotations: int
    quoted: Money
    accepted: int
    won: Money
    declined: int

    @property
    def win_rate(self) -> float:
        """The share of decided quotations that were accepted, as a fraction of one."""
        decided = self.accepted + self.declined
        if decided == 0:
            return 0.0
        return self.accepted / decided


@dataclass(frozen=True)
class TaxPeriod:
    """One month or quarter of tax: charged on the bills, given back on the credit notes."""

    period: str
    invoices: int
    charged: Money
    notes: int
    credited: Money

    net = _difference(
        "charged", "credited", "What the shop owes over the period: charged less what it gave back."
    )


@dataclass(frozen=True)
class TaxSite:
    """One site's tax: charged on the bills written for it, and given back on their notes."""

    customer_code: str
    site_code: str
    site_name: str
    invoices: int
    charged: Money
    notes: int
    credited: Money

    net = _difference(
        "charged", "credited", "What the site was charged net of what was credited back."
    )


@dataclass(frozen=True)
class TaxCustomer:
    """One account's tax: charged on its bills, and given back on the notes written off them."""

    customer_code: str
    customer_name: str
    invoices: int
    charged: Money
    notes: int
    credited: Money

    net = _difference(
        "charged", "credited", "What the account was charged net of what was credited back."
    )


@dataclass(frozen=True)
class RefundMonth:
    """One month of money going back to customers."""

    month: str
    refunds: int
    refunded: Money


@dataclass(frozen=True)
class RefundReasonQuarter:
    """One reason for refunding, and what it cost in one quarter."""

    reason: str
    quarter: str
    refunds: int
    refunded: Money

    def to_json(self) -> dict[str, object]:
        return {
            "reason": self.reason,
            "quarter": self.quarter,
            "refunds": self.refunds,
            "refunded": self.refunded.to_json(),
        }


@dataclass(frozen=True)
class RefundRow:
    """One refund: which bill it came off, how much, and why."""

    when: str
    invoice_number: str
    customer_code: str
    amount: Money
    reason: str
    actor: str


@dataclass(frozen=True)
class RefundSiteTotal:
    """What one site was given back, how often, and when the last one went out."""

    customer_code: str
    site_code: str
    site_name: str
    refunds: int
    refunded: Money
    last_refunded_at: str


@dataclass(frozen=True)
class RefundCustomerTotal:
    """What one account has had given back over a window."""

    customer_code: str
    refunds: int
    refunded: Money
    last_refunded_at: str


@dataclass(frozen=True)
class RefundReasonTotal:
    """What one reason for refunding has cost the shop over a window."""

    reason: str
    refunds: int
    refunded: Money
    last_refunded_at: str
