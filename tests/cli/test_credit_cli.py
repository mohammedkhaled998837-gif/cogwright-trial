"""Credit notes from the command line."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.cli.support import invoiced

from cogwright.cli.main import invoke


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


def _error(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().err)


def test_a_credit_note_comes_off_the_invoice(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    number = invoiced(capsys)
    assert (
        invoke(["billing", "credit", number, "--amount", "10.00", "--reason", "goodwill", "--json"])
        == 0
    )
    invoice = _json(capsys)
    assert invoice["credited"]["rendered"] == "10.00"
    assert invoice["outstanding"]["rendered"] == "41.53"
    assert invoice["state"] == "issued"

    assert invoke(["billing", "credit", number, "--amount", "41.53", "--reason", "job redone"]) == 0
    assert "credited" in capsys.readouterr().out
    assert invoke(["billing", "invoices", "--state", "credited", "--json"]) == 0
    assert [row["number"] for row in _json(capsys)] == [number]


def test_a_credit_note_needs_a_reason(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    number = invoiced(capsys)
    assert invoke(["billing", "credit", number, "--amount", "10.00", "--reason", " "]) == 2
    assert _error(capsys)["error"] == "validation_error"


def test_a_credit_larger_than_the_invoice_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    number = invoiced(capsys)
    assert invoke(["billing", "credit", number, "--amount", "99.00", "--reason", "oops"]) == 1
    error = _error(capsys)
    assert "larger than what the customer still owes" in error["message"]
    assert error["context"]["creditable"] == "51.53"


def test_a_refund_and_the_credit_it_makes_room_for(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    number = invoiced(capsys)
    assert invoke(["billing", "pay", number, "--amount", "51.53", "--json"]) == 0
    _json(capsys)

    assert invoke(["billing", "credit", number, "--amount", "10.00", "--reason", "goodwill"]) == 1
    assert "still owes" in _error(capsys)["message"]

    assert (
        invoke(["billing", "refund", number, "--amount", "10.00", "--reason", "overpaid", "--json"])
        == 0
    )
    refunded = _json(capsys)
    assert refunded["paid"]["rendered"] == "41.53"
    assert refunded["outstanding"]["rendered"] == "10.00"
    assert refunded["state"] == "part_paid"

    assert (
        invoke(["billing", "credit", number, "--amount", "10.00", "--reason", "goodwill", "--json"])
        == 0
    )
    credited = _json(capsys)
    assert credited["outstanding"]["rendered"] == "0.00"
    assert credited["state"] == "paid"

    assert invoke(["billing", "refund", number, "--amount", "99.00", "--reason", "too much"]) == 1
    assert "larger than what was paid" in _error(capsys)["message"]
