"""The morning and week reports: two commands and the window the week reads."""

from __future__ import annotations

import click

from cogwright.cli.commands import report_morning


def test_both_commands_are_defined_here() -> None:
    assert isinstance(report_morning.morning_command, click.Command)
    assert report_morning.morning_command.name == "morning"
    assert isinstance(report_morning.week_command, click.Command)
    assert report_morning.week_command.name == "week"
