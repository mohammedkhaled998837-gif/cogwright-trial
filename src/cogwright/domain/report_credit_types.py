"""The shapes the credit-note reads answer in.

A credit note is money given back on a bill that still stands, and the three reads of it - the note
itself, the reason it was given, the account it went to - answer three different questions, so the
shapes sit together here.
"""

from __future__ import annotations

from dataclasses import dataclass

from cogwright.specs.money import Money


@dataclass(frozen=True)
class CreditNoteRow:
    """One credit note: what it gave back, to whom, and why."""

    credited_at: str
    reason: str
    invoice_number: str
    customer_code: str
    amount: Money


@dataclass(frozen=True)
class CreditPeriod:
    """Money given back over a stretch of time - a quarter or a year - and how many notes."""

    period: str
    notes: int
    credited: Money


@dataclass(frozen=True)
class CreditAccount:
    """Money given back to one account, and how many notes it took."""

    customer_code: str
    customer_name: str
    notes: int
    credited: Money


@dataclass(frozen=True)
class CreditReason:
    """One reason the shop gave money back on a bill, and what it cost."""

    reason: str
    notes: int
    credited: Money


@dataclass(frozen=True)
class CreditMonth:
    """Money given back in one month, and how many notes it took."""

    month: str
    notes: int
    credited: Money
