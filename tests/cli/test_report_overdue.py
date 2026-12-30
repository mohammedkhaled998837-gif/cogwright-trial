"""The overdue module: the command it holds and the rows it prints."""

from __future__ import annotations

import json

import click
import pytest

from cogwright.cli.commands import report_overdue
from cogwright.domain.report_money_types import OverdueCustomer, OverdueSite
from cogwright.specs.money import Money


def _account() -> OverdueCustomer:
    return OverdueCustomer(
        customer_code="ACME",
        customer_name="Acme Water",
        invoices=2,
        due=Money(12538, "USD"),
        oldest_due_at="2026-11-01",
    )


def _site() -> OverdueSite:
    return OverdueSite(
        customer_code="ACME",
        site_code="MAIN",
        site_name="Main works",
        invoices=2,
        due=Money(12538, "USD"),
        oldest_due_at="2026-11-01",
    )


def test_the_module_holds_the_overdue_command() -> None:
    """The command the money module registers is defined here."""
    assert isinstance(report_overdue.overdue_command, click.Command)
    assert report_overdue.overdue_command.name == "overdue"


def test_the_account_board_prints_the_debt(capsys: pytest.CaptureFixture[str]) -> None:
    report_overdue._emit_overdue_customers([_account()], as_json=True)
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["due"] == "125.38"
    assert rows[0]["invoices"] == 2


def test_the_site_board_prints_the_debt(capsys: pytest.CaptureFixture[str]) -> None:
    report_overdue._emit_overdue_sites([_site()], as_json=True)
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["site"] == "MAIN"
    assert rows[0]["due"] == "125.38"


def test_the_site_board_prints_a_table(capsys: pytest.CaptureFixture[str]) -> None:
    report_overdue._emit_overdue_sites([_site()], as_json=False)
    assert "MAIN" in capsys.readouterr().out
