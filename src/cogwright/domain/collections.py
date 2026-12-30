"""Collections: who owes money, how late it is, and which notice goes out next.

The ageing report already says how much sits in each bucket. What a shop actually
needs on a Monday morning is the other half: which customer, which invoice, how many
days late, and what the next move is. That is the board, and `chase` is the record
that the move was made, so nobody sends the same final notice twice.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from cogwright.domain.base import Service
from cogwright.domain.report_types import days_past, receivable_bucket
from cogwright.specs.clock import Clock
from cogwright.specs.collections import LADDER, ChaseStep, step_for
from cogwright.specs.enums import InvoiceState
from cogwright.specs.errors import RuleViolationError
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import Invoice
from cogwright.specs.records.collections import CHASE_PREFIX, Chase
from cogwright.store.audit import AuditTrail
from cogwright.store.collections import ChaseRepository
from cogwright.store.database import Database
from cogwright.store.invoicing import InvoiceRepository

#: The entity name every collections audit entry is filed under.
COLLECTION_ENTITY = "invoice"

#: The invoice states that still owe money.
OPEN_STATES = frozenset({InvoiceState.ISSUED, InvoiceState.PART_PAID})


@dataclass(frozen=True)
class Receivable:
    """One open invoice, as the board shows it."""

    invoice_number: str
    customer_code: str
    due_at: str | None
    days_overdue: int
    outstanding: Money
    bucket: str
    next_step: str | None
    last_chased_at: str | None

    def to_json(self) -> dict[str, Any]:
        return {
            "invoice_number": self.invoice_number,
            "customer_code": self.customer_code,
            "due_at": self.due_at,
            "days_overdue": self.days_overdue,
            "outstanding": self.outstanding.to_json(),
            "bucket": self.bucket,
            "next_step": self.next_step,
            "last_chased_at": self.last_chased_at,
        }


@dataclass(frozen=True)
class CustomerBoardRow:
    """One account's side of the board: what is open, how late, and what goes out next."""

    customer_code: str
    invoices: int
    outstanding: Money
    oldest_days: int
    due_notices: int
    last_chased_at: str | None

    def to_json(self) -> dict[str, Any]:
        return {
            "customer": self.customer_code,
            "invoices": self.invoices,
            "outstanding": self.outstanding.to_json(),
            "oldest_days": self.oldest_days,
            "due_notices": self.due_notices,
            "last_chased_at": self.last_chased_at,
        }


class CollectionsService(Service):
    """The receivables board and the chase log behind it."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._invoices = InvoiceRepository(database)
        self._chases = ChaseRepository(database)

    # -- reading ----------------------------------------------------------
    def days_overdue(self, invoice: Invoice, *, as_of: datetime | None = None) -> int:
        """How many whole days past the due date an invoice is, never negative."""
        return self._days_past(invoice.due_at, as_of)

    def board(self, *, as_of: datetime | None = None) -> list[Receivable]:
        """Every open invoice with its age, its bucket and the notice it has earned."""
        rows = self._chases.open_receivables()
        board: list[Receivable] = []
        for row in rows:
            due_at = row["due_at"]
            days = self._days_past(None if due_at is None else str(due_at), as_of)
            earned = step_for(days)
            sent = self._chases.steps_sent(str(row["invoice_id"]))
            board.append(
                Receivable(
                    invoice_number=str(row["number"]),
                    customer_code=str(row["customer_code"]),
                    due_at=None if due_at is None else str(due_at),
                    days_overdue=days,
                    outstanding=Money(int(row["due_minor"]), str(row["currency"])),
                    bucket=receivable_bucket(days),
                    next_step=None if earned is None or earned.step in sent else earned.code,
                    last_chased_at=row["last_chased_at"],
                )
            )
        return board

    def board_by_customer(self, *, as_of: datetime | None = None) -> list[CustomerBoardRow]:
        """The board added up per account, the account that owes most first.

        The person making the calls rings accounts, not invoices, so the account is the unit
        of the question. The count of notices due says how many bills on that account have
        earned one that has not been sent, which is the next thing to do about it.
        """
        totals: dict[str, list[Receivable]] = {}
        for row in self.board(as_of=as_of):
            totals.setdefault(row.customer_code, []).append(row)
        built = [
            CustomerBoardRow(
                customer_code=code,
                invoices=len(rows),
                outstanding=Money(
                    sum(row.outstanding.minor for row in rows), rows[0].outstanding.currency
                ),
                oldest_days=max(row.days_overdue for row in rows),
                due_notices=sum(1 for row in rows if row.next_step is not None),
                last_chased_at=max(
                    (row.last_chased_at for row in rows if row.last_chased_at is not None),
                    default=None,
                ),
            )
            for code, rows in totals.items()
        ]
        return sorted(built, key=lambda row: (-row.outstanding.minor, row.customer_code))

    def history(self, invoice_number: str) -> list[Chase]:
        """The notices already sent about one invoice, oldest first."""
        invoice = self._invoices.by_number(invoice_number)
        return self._chases.for_invoice(invoice.id)

    # -- writing ----------------------------------------------------------
    def chase(self, invoice_number: str, *, actor: str, note: str = "") -> Chase:
        """Send the notice an invoice has earned, and record it."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            invoice = self._invoices.by_number(invoice_number)
            if invoice.state not in OPEN_STATES:
                raise RuleViolationError(
                    "only an unpaid invoice is chased",
                    number=invoice.number,
                    state=invoice.state.value,
                )
            if invoice.outstanding.is_zero:
                raise RuleViolationError("nothing is owed on that invoice", number=invoice.number)
            days = self.days_overdue(invoice)
            earned = self._earned_step(days, invoice)
            sent = self._chases.steps_sent(invoice.id)
            if earned.step in sent:
                raise RuleViolationError(
                    "that notice has already gone out",
                    number=invoice.number,
                    step=earned.code,
                    days_overdue=days,
                )
            chase = self._chases.add(
                Chase(
                    id=new_id(CHASE_PREFIX),
                    invoice_id=invoice.id,
                    invoice_number=invoice.number,
                    step=earned.step,
                    step_code=earned.code,
                    days_overdue=days,
                    outstanding=invoice.outstanding,
                    actor=actor,
                    note=note.strip(),
                    chased_at=self.stamp(),
                )
            )
            self.record(
                actor=actor,
                action="invoice.chase",
                entity=COLLECTION_ENTITY,
                entity_id=invoice.id,
                payload={
                    "number": invoice.number,
                    "step": earned.code,
                    "days_overdue": days,
                    "outstanding": invoice.outstanding.render(),
                },
            )
        return chase

    def _days_past(self, due_at: str | None, as_of: datetime | None) -> int:
        """Whole days past a due date, measured from `as_of` or from now."""
        moment = self.clock.now() if as_of is None else as_of
        return days_past(due_at, moment, self.clock.zone)

    def _earned_step(self, days: int, invoice: Invoice) -> ChaseStep:
        """The notice this invoice has earned, refusing one it is too young for."""
        earned = step_for(days)
        if earned is None:
            raise RuleViolationError(
                "the invoice is not late enough to chase",
                number=invoice.number,
                days_overdue=days,
                first_step=LADDER[0].code,
                first_step_days=LADDER[0].after_days,
            )
        return earned
