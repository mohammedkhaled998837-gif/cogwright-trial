"""The chases module: the command it holds and the rows it prints."""

from __future__ import annotations

import json

import click
import pytest

from cogwright.cli.commands import report_chases
from cogwright.domain.report_money_types import ChaseCustomer, ChaseSite
from cogwright.specs.money import Money


def _account() -> ChaseCustomer:
    return ChaseCustomer(
        customer_code="ACME",
        customer_name="Acme Water",
        notices=3,
        invoices=2,
        chased=Money(12538, "USD"),
        last_chased_at="2026-12-01",
    )


def _site() -> ChaseSite:
    return ChaseSite(
        customer_code="ACME",
        site_code="MAIN",
        site_name="Main works",
        notices=3,
        invoices=2,
        chased=Money(12538, "USD"),
        last_chased_at="2026-12-01",
    )


def test_the_module_holds_the_chases_command() -> None:
    assert isinstance(report_chases.chases_command, click.Command)
    assert report_chases.chases_command.name == "chases"


def test_the_account_board_prints_the_notices(capsys: pytest.CaptureFixture[str]) -> None:
    report_chases._emit_chase_customers([_account()], as_json=True)
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["notices"] == 3
    assert rows[0]["chased"] == "125.38"


def test_the_site_board_prints_the_notices(capsys: pytest.CaptureFixture[str]) -> None:
    report_chases._emit_chase_sites([_site()], as_json=True)
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["site"] == "MAIN"
    assert rows[0]["notices"] == 3


def test_the_site_board_prints_a_table(capsys: pytest.CaptureFixture[str]) -> None:
    report_chases._emit_chase_sites([_site()], as_json=False)
    assert "MAIN" in capsys.readouterr().out
