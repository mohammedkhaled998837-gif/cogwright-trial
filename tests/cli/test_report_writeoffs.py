"""The write-off module: the command it holds, the floor it parses, the periods it prints."""

from __future__ import annotations

import json

import click
import pytest

from cogwright.cli.commands import report_writeoffs
from cogwright.domain.report_money_types import WriteOffSite
from cogwright.specs.money import Money


def _site() -> WriteOffSite:
    return WriteOffSite(
        customer_code="ACME",
        site_code="MAIN",
        site_name="Main works",
        write_offs=2,
        written_off=Money(12538, "USD"),
        last_written_off_at="2026-12-01",
    )


def test_the_module_holds_the_write_off_command() -> None:
    assert isinstance(report_writeoffs.write_offs_command, click.Command)
    assert report_writeoffs.write_offs_command.name == "write-offs"


def test_the_site_board_prints_the_money(capsys: pytest.CaptureFixture[str]) -> None:
    report_writeoffs._emit_write_off_sites([_site()], as_json=True)
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["site"] == "MAIN"
    assert rows[0]["written_off"] == "125.38"


def test_the_site_board_prints_a_table(capsys: pytest.CaptureFixture[str]) -> None:
    report_writeoffs._emit_write_off_sites([_site()], as_json=False)
    assert "MAIN" in capsys.readouterr().out
