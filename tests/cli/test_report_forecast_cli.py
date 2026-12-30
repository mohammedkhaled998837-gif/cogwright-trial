"""The forecast command: the money due over the next few weeks, on the report group."""

from __future__ import annotations

import click

from cogwright.cli.commands import report_forecast


def test_the_forecast_command_is_a_report_command() -> None:
    """The module puts its own command on the group, so the group does not import it back."""
    assert isinstance(report_forecast.forecast_command, click.Command)
    assert report_forecast.forecast_command.name == "forecast"


def test_the_board_prints_the_week_the_money_falls_due() -> None:
    """The screen leads with the week, because that is the question the report answers."""
    assert report_forecast.FORECAST_BOARD.columns[0][1] == "week"
    assert report_forecast.FORECAST_BOARD.empty == "nothing is due in that window"
