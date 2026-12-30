"""A chase: one notice that went out about one late invoice.

The record keeps the facts as they were when the notice went out, not as they are
now. An invoice paid in full the day after an escalation still has to show that the
escalation was sent against a balance of what it was, or the customer's complaint
about being chased for money they had already paid cannot be answered.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from cogwright.specs.clock import from_iso
from cogwright.specs.collections import step_by_number
from cogwright.specs.errors import MoneyError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import INVOICE_PREFIX

CHASE_PREFIX = "chs"

_INVOICE_NUMBER = re.compile(r"^INV-\d{4}-\d{5}$")


@dataclass(frozen=True)
class Chase:
    """One notice sent about one invoice."""

    id: str
    invoice_id: str
    invoice_number: str
    step: int
    step_code: str
    days_overdue: int
    outstanding: Money
    actor: str
    note: str = ""
    chased_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, CHASE_PREFIX)
        parse_id(self.invoice_id, INVOICE_PREFIX)
        if _INVOICE_NUMBER.match(self.invoice_number) is None:
            raise ValidationError(
                "an invoice number looks like INV-0000-00000", number=self.invoice_number
            )
        rung = step_by_number(self.step)
        if self.step_code != rung.code:
            raise ValidationError(
                "the step code must be the ladder's code for that step",
                step=self.step,
                expected=rung.code,
                found=self.step_code,
            )
        if self.days_overdue < rung.after_days:
            raise ValidationError(
                "a notice cannot go out before its step is reached",
                step=rung.code,
                after_days=rung.after_days,
                days_overdue=self.days_overdue,
            )
        if self.outstanding.minor < 0:
            raise MoneyError("a chase cannot record a negative balance")
        if not self.actor.strip():
            raise ValidationError("a chase needs an actor")
        if self.chased_at:
            from_iso(self.chased_at)

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "invoice_id": self.invoice_id,
            "invoice_number": self.invoice_number,
            "step": self.step,
            "step_code": self.step_code,
            "days_overdue": self.days_overdue,
            "outstanding": self.outstanding.to_json(),
            "actor": self.actor,
            "note": self.note,
            "chased_at": self.chased_at,
        }
