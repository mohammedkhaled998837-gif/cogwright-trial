"""Statements of account: everything that moved money for one customer, in order.

A statement is what a shop sends when a customer says "we do not owe that". It has to
show the invoice, the payment, and the notice, in the order they happened, with a
running balance a person can add up by hand. The balance is built from the documents
themselves, not from a stored total, so it cannot drift away from them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from cogwright.domain.base import Service
from cogwright.specs.clock import day_of, from_iso
from cogwright.specs.errors import ValidationError
from cogwright.specs.money import Money
from cogwright.store.collections import ChaseRepository
from cogwright.store.customers import CustomerRepository
from cogwright.store.movements import movements as dated_movements


@dataclass(frozen=True)
class _Entry:
    when: str
    kind: str
    reference: str
    debit: int
    credit: int

    @property
    def delta(self) -> int:
        return self.debit - self.credit


@dataclass(frozen=True)
class StatementLine:
    """One movement on the account: an invoice, a payment, or a notice sent."""

    when: str
    kind: str
    reference: str
    debit: Money
    credit: Money
    balance: Money

    def to_json(self) -> dict[str, Any]:
        return {
            "when": self.when,
            "kind": self.kind,
            "reference": self.reference,
            "debit": self.debit.to_json(),
            "credit": self.credit.to_json(),
            "balance": self.balance.to_json(),
        }


@dataclass(frozen=True)
class Statement:
    """A customer's account over a period, with the balance it opened at."""

    customer_code: str
    currency: str
    since: str | None
    as_of: str | None
    opening: Money
    lines: tuple[StatementLine, ...]
    invoiced: Money
    paid: Money
    outstanding: Money
    notices: int
    write_offs: int = 0
    recoveries: int = 0
    given_up: Money | None = None
    came_back: Money | None = None
    until: str | None = None

    @property
    def given_up_money(self) -> Money:
        """What the shop let this account off inside the statement's window."""
        return self.given_up or Money.zero(self.currency)

    @property
    def came_back_money(self) -> Money:
        """What came in after the shop had already given up, inside the window."""
        return self.came_back or Money.zero(self.currency)

    def to_json(self) -> dict[str, Any]:
        return {
            "customer_code": self.customer_code,
            "currency": self.currency,
            "since": self.since,
            "as_of": self.as_of,
            "until": self.until,
            "opening": self.opening.to_json(),
            "lines": [line.to_json() for line in self.lines],
            "invoiced": self.invoiced.to_json(),
            "paid": self.paid.to_json(),
            "outstanding": self.outstanding.to_json(),
            "notices": self.notices,
            "write_offs": self.write_offs,
            "recoveries": self.recoveries,
            "given_up": self.given_up_money.to_json(),
            "came_back": self.came_back_money.to_json(),
        }


class StatementService(Service):
    """Builds a statement of account from the documents that moved the money."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._customers = CustomerRepository(self.database)
        self._chases = ChaseRepository(self.database)

    def statement(
        self,
        customer_id: str,
        *,
        since: str | None = None,
        as_of: str | None = None,
        until: str | None = None,
    ) -> Statement:
        """Every movement on the account from `since` onwards, oldest first.

        `as_of` reads the account as it stood at the end of that day: a payment recorded
        later had not happened yet, so it must not appear in a statement being sent to a
        customer about a balance they are querying. `until` is the other end of the same
        idea, exclusive of its own day, so two statements that meet at a midnight share no
        movement and the money in a month can be added up without counting anything twice.
        """
        customer = self._customers.get(customer_id)
        currency = customer.currency
        for label, value in (("since", since), ("as_of", as_of), ("until", until)):
            if value is not None and len(value) != 10:
                raise ValidationError(f"{label} must be a date like 2026-03-04", **{label: value})
        if since is not None and as_of is not None and since > as_of:
            raise ValidationError("the window ends before it starts", since=since, as_of=as_of)
        if since is not None and until is not None and since >= until:
            raise ValidationError("the window ends before it starts", since=since, until=until)

        start, end, last = (_day(value) for value in (since, until, as_of))
        opening_minor = 0
        kept: list[_Entry] = []
        for entry in self._movements(customer.id):
            day = day_of(from_iso(entry.when), self.clock.zone)
            if (end and day >= end) or (last and day > last):
                continue
            if start and day < start:
                opening_minor += entry.delta
            else:
                kept.append(entry)

        balance = opening_minor
        lines: list[StatementLine] = []
        for entry in kept:
            balance += entry.delta
            lines.append(
                StatementLine(
                    when=entry.when,
                    kind=entry.kind,
                    reference=entry.reference,
                    debit=Money(entry.debit, currency),
                    credit=Money(entry.credit, currency),
                    balance=Money(balance, currency),
                )
            )
        invoiced = sum(e.delta for e in kept if e.kind in {"invoice", "void", "credit"})
        paid = sum(e.credit for e in kept if e.kind in {"payment", "recovery"})
        paid -= sum(e.debit for e in kept if e.kind == "refund")
        notices = sum(1 for line in lines if line.kind == "notice")
        write_off_lines = [line for line in lines if line.kind == "write-off"]
        recovery_lines = [line for line in lines if line.kind == "recovery"]
        write_offs = len(write_off_lines)
        recoveries = len(recovery_lines)
        return Statement(
            customer_code=customer.code,
            currency=currency,
            since=since,
            as_of=as_of,
            opening=Money(opening_minor, currency),
            lines=tuple(lines),
            invoiced=Money(invoiced, currency),
            paid=Money(paid, currency),
            outstanding=Money(balance, currency),
            notices=notices,
            write_offs=write_offs,
            recoveries=recoveries,
            given_up=Money(sum(line.credit.minor for line in write_off_lines), currency),
            came_back=Money(sum(line.debit.minor for line in recovery_lines), currency),
            until=until,
        )

    def _movements(self, customer_id: str) -> list[_Entry]:
        entries: list[_Entry] = []
        for row in dated_movements(self.database, zone=self.clock.zone, account=customer_id):
            kind = str(row["kind"])
            delta = int(row["delta"])
            # The recovered share both reinstates and settles debt. Print it once,
            # with both sides visible, leaving ordinary cash on the payment line.
            if kind == "payment":
                delta += int(row["matched"])
                if not delta:
                    continue
            credit = max(-delta, 0)
            if kind == "recovery" and row["paired"]:
                credit = delta
            entries.append(_Entry(row["at"], kind, row["number"], max(delta, 0), credit))
        for chase in self._chases.for_customer(customer_id):
            entries.append(
                _Entry(chase.chased_at, "notice", f"{chase.invoice_number} {chase.step_code}", 0, 0)
            )
        entries.sort(key=lambda entry: (entry.when, entry.kind == "notice"))
        return entries


def _day(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError as invalid:
        raise ValidationError("expected a date like 2026-03-04", value=value) from invalid
