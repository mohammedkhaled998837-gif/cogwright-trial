"""`billing invoices --overdue` has to read the shop's day, not the UTC one."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from tests.cli.support import invoiced

from cogwright.cli.main import invoke
from cogwright.specs.clock import FixedClock


@pytest.fixture
def cli_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    database = tmp_path / "cogwright.db"
    monkeypatch.setenv("COGWRIGHT_DB", str(database))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "ops")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")
    monkeypatch.setenv("COGWRIGHT_TAX_RATE_BP", "1450")
    return database


def _json(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().out)


def _freeze(monkeypatch: pytest.MonkeyPatch, moment: datetime) -> None:
    monkeypatch.setattr(
        "cogwright.cli.runtime.SystemClock", lambda zone="UTC": FixedClock(moment, zone)
    )


def _bill_due_at(database: Path, due: datetime) -> None:
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE invoices SET due_at = ?", (due.strftime("%Y-%m-%dT%H:%M:%S.000Z"),)
        )


def test_the_same_bill_is_overdue_in_cairo_and_not_in_utc(
    cli_env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bill due at nine at night is still today in UTC and already yesterday in Cairo."""
    invoiced(capsys)
    capsys.readouterr()
    due = datetime(2026, 4, 3, 21, 0, tzinfo=timezone.utc)
    _bill_due_at(cli_env, due)
    moment = due.replace(hour=22, minute=40)

    _freeze(monkeypatch, moment)
    monkeypatch.setenv("COGWRIGHT_TZ", "Africa/Cairo")
    assert invoke(["billing", "invoices", "--overdue", "--json"]) == 0
    assert [row["number"] for row in _json(capsys)] == ["INV-2026-00001"]

    monkeypatch.setenv("COGWRIGHT_TZ", "UTC")
    assert invoke(["billing", "invoices", "--overdue", "--json"]) == 1
