"""Doctor's money check: a running total that drifted from its rows is caught."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.cli.doctor import _summary_lines, inspect
from cogwright.cli.runtime import Runtime
from cogwright.config import Settings
from cogwright.specs.clock import FixedClock
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database
from cogwright.store.integrity_money import money_problems, money_summary


def _runtime(database: Database) -> Runtime:
    """A runtime over the same file the test already has open."""
    return Runtime(Settings(db_path=database._config.path))


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def _invoiced(shop: Workshop) -> str:
    return shop.billing.invoice(shop.released(), actor="ops").number


def test_a_clean_book_has_no_problems(shop: Workshop) -> None:
    assert money_problems(shop.database) == []


def test_payments_credits_and_write_offs_all_agree_with_their_rows(shop: Workshop) -> None:
    number = _invoiced(shop)
    invoice = shop.billing.invoice_by_number(number)
    shop.billing.pay(number, actor="ops", amount=Money(1000))
    shop.billing.credit(number, actor="ops", reason="short delivery", amount=Money(500))
    shop.billing.write_off(number, actor="manager", reason="gone", amount=Money(250))
    assert money_problems(shop.database) == []
    summary = money_summary(shop.database)
    assert summary is not None
    assert int(summary["total_minor"]) == invoice.total.minor
    assert int(summary["paid_minor"]) == 1000
    assert int(summary["credited_minor"]) == 500
    assert int(summary["written_off_minor"]) == 250


def test_a_recovered_write_off_comes_back_off_the_total(shop: Workshop) -> None:
    number = _invoiced(shop)
    total = shop.billing.invoice_by_number(number).total
    shop.billing.write_off(number, actor="manager", reason="gone")
    shop.billing.pay(number, actor="ops", amount=Money(400))
    assert money_problems(shop.database) == []
    summary = money_summary(shop.database)
    assert summary is not None
    assert int(summary["written_off_minor"]) == total.minor - 400


def test_a_drifted_paid_total_is_reported_by_invoice_number(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(1000))
    shop.database.execute("UPDATE invoices SET paid_minor = paid_minor + 1")
    problems = money_problems(shop.database)
    assert len(problems) == 1
    assert problems[0].startswith(f"{number}: paid is 1001 but its rows say 1000")


def test_a_drifted_credited_total_is_reported(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.credit(number, actor="ops", reason="goodwill", amount=Money(700))
    shop.database.execute("UPDATE invoices SET credited_minor = 0")
    problems = money_problems(shop.database)
    assert problems == [f"{number}: credited is 0 but its rows say 700"]


def test_a_drifted_write_off_total_is_reported(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.write_off(number, actor="manager", reason="gone", amount=Money(1200))
    shop.database.execute("UPDATE invoices SET written_off_minor = written_off_minor - 200")
    problems = money_problems(shop.database)
    assert problems == [f"{number}: written off is 1000 but its rows say 1200"]


def test_doctor_says_healthy_and_names_the_problem_when_one_appears(shop: Workshop) -> None:
    number = _invoiced(shop)
    shop.billing.pay(number, actor="ops", amount=Money(300))
    healthy = inspect(_runtime(shop.database))
    assert healthy["ok"] is True
    assert healthy["money"]["problems"] == []
    assert any("totals match their rows" in line for line in _summary_lines(healthy))
    shop.database.execute("UPDATE invoices SET paid_minor = 0")
    broken = inspect(_runtime(shop.database))
    assert broken["ok"] is False
    assert len(broken["money"]["problems"]) == 1
    assert any("1 totals disagree" in line for line in _summary_lines(broken))
