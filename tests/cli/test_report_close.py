"""The close module: the command it holds and the row the site board builds."""

from __future__ import annotations

import click

from cogwright.cli.commands import report_close
from cogwright.domain.report_money_types import CloseSite
from cogwright.specs.money import Money


def _site() -> CloseSite:
    return CloseSite(
        customer_code="ACME",
        site_code="MAIN",
        site_name="Main works",
        bills=2,
        invoiced=Money(20000, "USD"),
        received=Money(15000, "USD"),
        refunded=Money(1000, "USD"),
        written_off=Money(2000, "USD"),
        recovered=Money(500, "USD"),
    )


def test_the_module_holds_the_close_command() -> None:
    """The command the book module registers is defined here."""
    assert isinstance(report_close.close_command, click.Command)
    assert report_close.close_command.name == "close"


def test_the_site_board_shows_what_the_site_was_worth() -> None:
    """Billed, less refunds and write-offs, plus what came back."""
    built = report_close.CLOSE_SITE_BOARD.build(_site())
    assert built["site"] == "MAIN"
    assert built["invoiced"] == "200.00"
    assert built["net"] == "175.00"


def test_the_period_board_is_attached() -> None:
    """The close reads by period too, and that board is part of the module."""
    assert report_close.CLOSE_PERIOD_BOARD is not None
