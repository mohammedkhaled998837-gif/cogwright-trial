"""The ageing module: the board it registers and the rows it prints."""

from __future__ import annotations

import json
from typing import Any

import click
import pytest

from cogwright.cli.commands import report_aging
from cogwright.domain.report_money_types import CustomerAgingRow, SiteAgingRow
from cogwright.specs.money import Money


def _customer() -> CustomerAgingRow:
    return CustomerAgingRow(
        customer_code="ACME",
        customer_name="Acme Water",
        current=Money(1000, "USD"),
        b1_30=Money(2500, "USD"),
        b31_60=Money.zero("USD"),
        b61_90=Money.zero("USD"),
        b90_plus=Money(500, "USD"),
    )


def _site() -> SiteAgingRow:
    return SiteAgingRow(
        customer_code="ACME",
        site_code="MAIN",
        site_name="Main works",
        invoices=2,
        current=Money(1000, "USD"),
        b1_30=Money(2500, "USD"),
        b31_60=Money.zero("USD"),
        b61_90=Money.zero("USD"),
        b90_plus=Money(500, "USD"),
    )


def test_the_module_holds_the_aging_command() -> None:
    """The command the money module registers is defined here."""
    assert report_aging.aging_command.name == "aging"
    assert isinstance(report_aging.aging_command, click.Command)


def test_the_account_board_prints_every_bucket(capsys: pytest.CaptureFixture[str]) -> None:
    """The account row carries the five buckets, and the total is their sum."""
    report_aging._emit_customer_aging([_customer()], as_json=True)
    rows: list[dict[str, Any]] = json.loads(capsys.readouterr().out)
    assert rows[0]["customer"] == "ACME"
    assert rows[0]["total"] == "40.00"
    assert rows[0]["90+"] == "5.00"


def test_the_account_board_prints_a_table(capsys: pytest.CaptureFixture[str]) -> None:
    """The same row, printed for a person rather than for a program."""
    report_aging._emit_customer_aging([_customer()], as_json=False)
    printed = capsys.readouterr().out
    assert "ACME" in printed
    assert "90+" in printed


def test_the_site_board_prints_every_bucket(capsys: pytest.CaptureFixture[str]) -> None:
    """A site's debt is the same five buckets, with the site beside the account."""
    report_aging._emit_site_aging([_site()], as_json=True)
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["site"] == "MAIN"
    assert rows[0]["total"] == "40.00"
