"""A write to a file that is already there is refused, and the file is left alone."""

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


def _error(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().err)


def test_an_export_refuses_to_replace_a_file_that_is_already_there(
    cli_env: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The file that is there is somebody's; a command that overwrites it loses it silently."""
    target = tmp_path / "customers.csv"
    target.write_text("keep me\n")
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme", "--json"])
    capsys.readouterr()

    assert invoke(["export", "customers", "--to", str(target)]) == 2
    error = _error(capsys)
    assert error["error"] == "usage_error"
    assert "--force" in error["message"]
    assert target.read_text() == "keep me\n"

    assert invoke(["export", "customers", "--to", str(target), "--force"]) == 0
    assert target.read_text() != "keep me\n"


def test_a_statement_refuses_to_replace_a_file_that_is_already_there(
    cli_env: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The statement's --to is a write like any other, so it takes the same check."""
    invoiced(capsys)
    capsys.readouterr()
    target = tmp_path / "acme.csv"
    target.write_text("keep me\n")

    assert invoke(["customer", "statement", "ACME", "--to", str(target)]) == 2
    error = _error(capsys)
    assert error["error"] == "usage_error"
    assert str(target) in error["message"]
    assert target.read_text() == "keep me\n"

    assert invoke(["customer", "statement", "ACME", "--to", str(target), "--force"]) == 0
    assert "opening" in target.read_text()
