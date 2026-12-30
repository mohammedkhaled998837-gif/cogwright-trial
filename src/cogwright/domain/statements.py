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
from cogwright.store.invoicing import InvoiceRepository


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
        self._invoices = InvoiceRepository(self.database)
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

        movements = self._movements(customer.id)
        if until is not None:
            # Exclusive of the day itself, so a statement "to the first of April" stops before
            # it: the money that moved on the first belongs to the next statement.
            movements = [
                movement
                for movement in movements
                if day_of(from_iso(movement[0]), self.clock.zone) < date.fromisoformat(until)
            ]
        if as_of is not None:
            # The whole of the day is included: a statement "as at the 4th" is written at the
            # end of the 4th, not at its first minute.
            limit = f"{as_of}T23:59:59.999Z"
            movements = [movement for movement in movements if movement[0] <= limit]
        opening_minor = 0
        kept: list[tuple[str, int, str, str, int]] = []
        for when, order, kind, reference, delta in movements:
            if since is not None and day_of(from_iso(when), self.clock.zone) < date.fromisoformat(
                since
            ):
                opening_minor += delta
            else:
                kept.append((when, order, kind, reference, delta))

        balance = opening_minor
        lines: list[StatementLine] = []
        for when, _, kind, reference, delta in kept:
            balance += delta
            lines.append(
                StatementLine(
                    when=when,
                    kind=kind,
                    reference=reference,
                    debit=Money(max(delta, 0), currency),
                    credit=Money(max(-delta, 0), currency),
                    balance=Money(balance, currency),
                )
            )
        invoiced = sum(line.debit.minor for line in lines)
        paid = sum(line.credit.minor for line in lines)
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
            came_back=Money(sum(line.credit.minor for line in recovery_lines), currency),
            until=until,
        )

    def _movements(self, customer_id: str) -> list[tuple[str, int, str, str, int]]:
        """Every movement as (when, tie-break, kind, reference, signed minor units).

        The tie-break keeps an invoice ahead of a payment made in the same millisecond,
        so the running balance never shows a payment before the bill it paid.
        """
        movements: list[tuple[str, int, str, str, int]] = []
        for invoice in self._invoices.all_for_customer(customer_id):
            movements.append(
                (
                    invoice.issued_at or invoice.created_at,
                    0,
                    "invoice",
                    invoice.number,
                    invoice.total.minor,
                )
            )
        # A recovery is a payment that came after a write-off: the same money, so it is shown
        # once, under the name that explains why it arrived late.
        recoveries = self._invoices.recoveries_for_customer(customer_id)
        recovered_payments = {str(row["payment_id"]) for row in recoveries}
        for row in self._invoices.payments_for_customer(customer_id):
            if str(row["id"]) in recovered_payments:
                continue
            movements.append(
                (
                    str(row["paid_at"]),
                    1,
                    "payment",
                    str(row["invoice_number"]),
                    -int(row["amount_minor"]),
                )
            )
        for row in self._invoices.refunds_for_customer(customer_id):
            movements.append(
                (
                    str(row["refunded_at"]),
                    1,
                    "refund",
                    str(row["invoice_number"]),
                    int(row["amount_minor"]),
                )
            )
        for row in self._invoices.credit_notes_for_customer(customer_id):
            movements.append(
                (
                    str(row["credited_at"]),
                    1,
                    "credit",
                    str(row["invoice_number"]),
                    -int(row["amount_minor"]),
                )
            )
        # A write-off is shown as the amount the invoice carries today, at the moment of the
        # latest decision: money that came back afterwards has already reduced it, and showing
        # the original figure beside the recovery would subtract the same money twice.
        given_up: dict[str, tuple[str, int]] = {}
        for row in self._invoices.write_offs_for_customer(customer_id):
            number = str(row["invoice_number"])
            when = str(row["written_off_at"])
            latest, _ = given_up.get(number, ("", 0))
            given_up[number] = (max(when, latest), 0)
        for invoice in self._invoices.all_for_customer(customer_id):
            if invoice.number in given_up and invoice.written_off_amount.minor > 0:
                movements.append(
                    (
                        given_up[invoice.number][0],
                        1,
                        "write-off",
                        invoice.number,
                        -invoice.written_off_amount.minor,
                    )
                )
        for row in recoveries:
            # Named apart because it came after the shop had given up on the bill.
            movements.append(
                (
                    str(row["recovered_at"]),
                    1,
                    "recovery",
                    str(row["invoice_number"]),
                    -int(row["amount_minor"]),
                )
            )
        for chase in self._chases.for_customer(customer_id):
            movements.append(
                (chase.chased_at, 2, "notice", f"{chase.invoice_number} {chase.step_code}", 0)
            )
        movements.sort(key=lambda movement: (movement[0], movement[1], movement[3]))
        return movements
