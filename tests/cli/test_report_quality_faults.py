"""The two quality reports that read a return window."""

from __future__ import annotations

import click

from cogwright.cli.commands import report_quality, report_quality_faults


def test_the_quality_module_still_registers_both_reports() -> None:
    """The commands moved, the registration did not: both names still come from one module."""
    assert report_quality.rework_command is report_quality_faults.rework_command
    assert report_quality.repeat_faults_command is report_quality_faults.repeat_faults_command


def test_the_window_ceiling_is_the_same_object_in_both_modules() -> None:
    """A report cannot accept a longer window than the module that declares the limit."""
    assert report_quality.MAX_WITHIN_DAYS == report_quality_faults.MAX_WITHIN_DAYS


def test_the_moved_commands_are_still_click_commands() -> None:
    for command in (
        report_quality_faults.rework_command,
        report_quality_faults.repeat_faults_command,
    ):
        assert isinstance(command, click.Command)
