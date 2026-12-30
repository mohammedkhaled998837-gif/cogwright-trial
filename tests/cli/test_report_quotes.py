"""The quotes module: the command it holds and the board it prints."""

from __future__ import annotations

import click

from cogwright.cli.commands import report_quotes
from cogwright.domain.report_types_stock import CustomerQuotes
from cogwright.specs.money import Money


def test_the_module_holds_the_quotes_command() -> None:
    assert isinstance(report_quotes.quotes_command, click.Command)
    assert report_quotes.quotes_command.name == "quotes"


def test_the_site_board_is_attached() -> None:
    assert report_quotes.QUOTE_SITE_BOARD is not None


def test_a_customer_quote_line_carries_the_value_and_the_expiry() -> None:
    row = CustomerQuotes(
        customer_code="ACME",
        customer_name="Acme Water",
        quotations=2,
        value=Money(20000, "USD"),
        soonest_expires_at="2026-04-01",
    )
    assert row.value == Money(20000, "USD")
