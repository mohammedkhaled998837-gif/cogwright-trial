"""Collections rules: what is late, which notice it has earned, and what is refused."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from tests.workshop import Workshop

from cogwright.domain.collections import CollectionsService
from cogwright.domain.reports import ReportService
from cogwright.specs.clock import FixedClock, from_iso
from cogwright.specs.collections import LADDER, ChaseStep, step_by_number, step_for
from cogwright.specs.errors import (
    ConflictError,
    MoneyError,
    NotFoundError,
    RuleViolationError,
    ValidationError,
)
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.collections import CHASE_PREFIX, Chase
from cogwright.store.audit import AuditTrail
from cogwright.store.collections import ChaseRepository
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def _due(shop: Workshop) -> datetime:
    """The instant the invoice on the workbench falls due."""
    invoice = shop.billing.invoice_by_number("INV-2026-00001")
    assert invoice.due_at is not None
    return from_iso(invoice.due_at)


def _later(shop: Workshop, days: int) -> FixedClock:
    """A clock standing `days` past the invoice's due date."""
    return FixedClock(_due(shop) + timedelta(days=days))


def _invoiced(shop: Workshop) -> str:
    """A released job with its invoice issued, which is what collections works on."""
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    return order_id


def _collections(shop: Workshop, days: int) -> CollectionsService:
    """The collections service as it stands `days` after the invoice went out."""
    clock = _later(shop, days)
    return CollectionsService(shop.database, clock, AuditTrail(shop.database, clock))


def test_the_ladder_only_earns_a_step_once_its_day_arrives() -> None:
    assert step_for(0) is None
    assert step_for(6) is None
    assert step_for(7) is LADDER[0]
    assert step_for(21) is LADDER[1]
    assert step_for(44) is LADDER[1]
    assert step_for(45) is LADDER[2]
    assert step_for(10_000) is LADDER[3]


def test_a_step_is_looked_up_by_its_number_and_unknown_ones_are_refused() -> None:
    assert step_by_number(3).code == "final_notice"
    with pytest.raises(ValidationError, match="no such collection step"):
        step_by_number(9)


def test_the_board_names_the_invoice_its_age_and_its_next_notice(shop: Workshop) -> None:
    _invoiced(shop)
    board = _collections(shop, 8).board()
    assert len(board) == 1
    row = board[0]
    assert row.invoice_number == "INV-2026-00001"
    assert row.customer_code == "ACME"
    assert row.days_overdue == 8
    assert row.bucket == "1-30"
    assert row.outstanding == Money(12538)
    assert row.next_step == "reminder"
    assert row.last_chased_at is None


def test_a_fresh_invoice_has_nothing_to_chase(shop: Workshop) -> None:
    _invoiced(shop)
    collections = _collections(shop, 3)
    assert collections.board()[0].next_step is None
    with pytest.raises(RuleViolationError, match="not late enough") as raised:
        collections.chase("INV-2026-00001", actor="ops")
    assert raised.value.context["first_step_days"] == 7
    assert raised.value.context["days_overdue"] == 3


def test_chasing_records_the_hardest_notice_the_invoice_earned(shop: Workshop) -> None:
    _invoiced(shop)
    collections = _collections(shop, 30)
    chase = collections.chase("INV-2026-00001", actor="clerk", note="rang the office")
    assert chase.step_code == "second_notice"
    assert chase.step == 2
    assert chase.days_overdue == 30
    assert chase.outstanding == Money(12538)
    assert chase.note == "rang the office"
    assert chase.id.startswith(CHASE_PREFIX + "_")
    trail = AuditTrail(shop.database, _later(shop, 30))
    entries = trail.history(entity="invoice", entity_id=chase.invoice_id)
    assert next(entry.action for entry in entries) == "invoice.chase"
    assert entries[0].payload["step"] == "second_notice"


def test_the_same_notice_never_goes_out_twice(shop: Workshop) -> None:
    _invoiced(shop)
    collections = _collections(shop, 30)
    collections.chase("INV-2026-00001", actor="clerk")
    with pytest.raises(RuleViolationError, match="already gone out") as raised:
        collections.chase("INV-2026-00001", actor="clerk")
    assert raised.value.context["step"] == "second_notice"
    assert len(collections.history("INV-2026-00001")) == 1


def test_a_very_late_invoice_starts_at_the_hardest_notice(shop: Workshop) -> None:
    _invoiced(shop)
    collections = _collections(shop, 80)
    chase = collections.chase("INV-2026-00001", actor="manager")
    assert chase.step_code == "escalation"
    with pytest.raises(RuleViolationError, match="already gone out"):
        collections.chase("INV-2026-00001", actor="manager")


def test_a_paid_invoice_is_not_chased_and_leaves_the_board(shop: Workshop) -> None:
    _invoiced(shop)
    shop.billing.pay("INV-2026-00001", actor="ops", amount=Money(12538))
    collections = _collections(shop, 30)
    assert collections.board() == []
    with pytest.raises(RuleViolationError, match="only an unpaid invoice"):
        collections.chase("INV-2026-00001", actor="ops")


def test_a_part_payment_keeps_the_invoice_on_the_board_with_what_is_left(
    shop: Workshop,
) -> None:
    _invoiced(shop)
    shop.billing.pay("INV-2026-00001", actor="ops", amount=Money(2538))
    row = _collections(shop, 22).board()[0]
    assert row.outstanding == Money(10000)
    assert row.next_step == "second_notice"


def test_a_void_invoice_is_not_chased(shop: Workshop) -> None:
    _invoiced(shop)
    shop.billing.void("INV-2026-00001", actor="ops")
    collections = _collections(shop, 30)
    assert collections.board() == []
    with pytest.raises(RuleViolationError, match="only an unpaid invoice"):
        collections.chase("INV-2026-00001", actor="ops")


def test_the_board_can_be_aged_against_another_day(shop: Workshop) -> None:
    _invoiced(shop)
    collections = _collections(shop, 0)
    row = collections.board(as_of=_due(shop) + timedelta(days=40))[0]
    assert row.days_overdue == 40
    assert row.bucket == "31-60"
    assert row.next_step == "second_notice"


def test_history_is_oldest_first(shop: Workshop) -> None:
    _invoiced(shop)
    _collections(shop, 30).chase("INV-2026-00001", actor="clerk")
    _collections(shop, 50).chase("INV-2026-00001", actor="manager")
    history = _collections(shop, 50).history("INV-2026-00001")
    assert [chase.step_code for chase in history] == ["second_notice", "final_notice"]
    assert history[0].chased_at < history[1].chased_at


def test_a_chase_needs_an_actor(shop: Workshop) -> None:
    _invoiced(shop)
    with pytest.raises(ValidationError, match="needs an actor"):
        _collections(shop, 30).chase("INV-2026-00001", actor="  ")


def test_the_database_refuses_the_same_rung_twice(shop: Workshop) -> None:
    _invoiced(shop)
    collections = _collections(shop, 30)
    chase = collections.chase("INV-2026-00001", actor="clerk")
    repository = ChaseRepository(shop.database)
    with pytest.raises(ConflictError, match="already exists"):
        repository.add(
            Chase(
                id=new_id(CHASE_PREFIX),
                invoice_id=chase.invoice_id,
                invoice_number=chase.invoice_number,
                step=chase.step,
                step_code=chase.step_code,
                days_overdue=chase.days_overdue,
                outstanding=chase.outstanding,
                actor="clerk",
                chased_at=chase.chased_at,
            )
        )


def test_a_chase_record_refuses_a_step_it_has_not_reached() -> None:
    with pytest.raises(ValidationError, match="before its step is reached"):
        Chase(
            id=new_id(CHASE_PREFIX),
            invoice_id=new_id("inv"),
            invoice_number="INV-2026-00001",
            step=3,
            step_code="final_notice",
            days_overdue=2,
            outstanding=Money(1000),
            actor="clerk",
        )


def test_a_chase_record_refuses_a_code_the_ladder_does_not_use() -> None:
    with pytest.raises(ValidationError, match="ladder's code"):
        Chase(
            id=new_id(CHASE_PREFIX),
            invoice_id=new_id("inv"),
            invoice_number="INV-2026-00001",
            step=2,
            step_code="reminder",
            days_overdue=30,
            outstanding=Money(1000),
            actor="clerk",
        )


def test_an_invoice_without_a_due_date_is_not_late(shop: Workshop) -> None:
    order_id = shop.released()
    issued = shop.billing.invoice(order_id, actor="ops")
    undated = replace(issued, due_at=None)
    assert _collections(shop, 90).days_overdue(undated) == 0


def test_the_chase_log_keeps_a_notice_it_can_read_back(shop: Workshop) -> None:
    _invoiced(shop)
    chase = _collections(shop, 30).chase("INV-2026-00001", actor="clerk")
    repository = ChaseRepository(shop.database)
    assert repository.get(chase.id) == chase
    with pytest.raises(NotFoundError, match="no such chase"):
        repository.get(new_id(CHASE_PREFIX))


def test_a_chase_record_refuses_a_number_that_is_not_an_invoice() -> None:
    with pytest.raises(ValidationError, match="looks like INV"):
        Chase(
            id=new_id(CHASE_PREFIX),
            invoice_id=new_id("inv"),
            invoice_number="not-an-invoice",
            step=1,
            step_code="reminder",
            days_overdue=10,
            outstanding=Money(1000),
            actor="clerk",
        )


def test_a_chase_record_refuses_a_negative_balance_and_an_empty_actor() -> None:
    with pytest.raises(MoneyError, match="negative balance"):
        Chase(
            id=new_id(CHASE_PREFIX),
            invoice_id=new_id("inv"),
            invoice_number="INV-2026-00001",
            step=1,
            step_code="reminder",
            days_overdue=10,
            outstanding=Money(-1),
            actor="clerk",
        )
    with pytest.raises(ValidationError, match="needs an actor"):
        Chase(
            id=new_id(CHASE_PREFIX),
            invoice_id=new_id("inv"),
            invoice_number="INV-2026-00001",
            step=1,
            step_code="reminder",
            days_overdue=10,
            outstanding=Money(1000),
            actor="   ",
        )


def test_a_chase_record_reads_back_the_instant_it_was_sent() -> None:
    with pytest.raises(ValidationError, match="ISO 8601"):
        Chase(
            id=new_id(CHASE_PREFIX),
            invoice_id=new_id("inv"),
            invoice_number="INV-2026-00001",
            step=1,
            step_code="reminder",
            days_overdue=10,
            outstanding=Money(1000),
            actor="clerk",
            chased_at="yesterday",
        )


def test_a_ladder_rung_refuses_an_impossible_definition() -> None:
    with pytest.raises(ValidationError, match="numbered from one"):
        ChaseStep(step=0, code="reminder", after_days=7)
    with pytest.raises(ValidationError, match="needs a code"):
        ChaseStep(step=1, code="  ", after_days=7)
    with pytest.raises(ValidationError, match="at least a day"):
        ChaseStep(step=1, code="reminder", after_days=0)


def test_the_chasing_can_be_counted_month_by_month(shop: Workshop) -> None:
    """A month of notices, with the money they were about."""
    reports = ReportService(shop.database, shop.clock, "USD")
    assert reports.collections_by_month() == []

    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.database.execute(
        "UPDATE invoices SET due_at = '2026-01-01T00:00:00.000Z' WHERE number = ?", (number,)
    )
    _collections(shop, 40).chase(number, actor="clerk", note="rang them")
    month = reports.collections_by_month()[0]
    # The notice is filed on the day it went out, forty days after the fixed clock: February.
    assert month.month == "2026-02"
    assert month.notices == 1
    assert month.invoices == 1
    assert month.chased.minor > 0


def test_the_board_can_be_added_up_per_account(shop: Workshop) -> None:
    """One account's side of the board: what is open, how late, and what is waiting to go out."""
    service = CollectionsService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))
    shop.billing.invoice(shop.released(), actor="ops")
    shop.database.execute("UPDATE invoices SET due_at = '2026-01-01T00:00:00.000Z'")

    rows = service.board_by_customer()
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].invoices == 1
    assert rows[0].outstanding == Money(12538)
    assert rows[0].oldest_days >= 60
    assert rows[0].due_notices == 1
    assert rows[0].last_chased_at is None


def test_an_account_with_nothing_open_is_in_no_board(shop: Workshop) -> None:
    """An account that owes nothing has no line to ring about."""
    service = CollectionsService(shop.database, shop.clock, AuditTrail(shop.database, shop.clock))
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(12538))

    assert service.board_by_customer() == []
