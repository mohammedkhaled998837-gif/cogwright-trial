"""Import files that are wrong in ordinary ways, answered as usage errors.

A file in the wrong encoding, a row with more values than the header, a CSV that stops
mid-row: these are mistakes an operator makes, and each one has to come back as a reason
with a row number, not as a traceback with a reference.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from cogwright.cli.main import invoke


def _import(where: Path, contents: bytes, command: str = "customers") -> tuple[int, str]:
    source = where / "rows.csv"
    source.write_bytes(contents)
    status = invoke(["import", command, "--from", str(source)])
    return status, ""


@pytest.fixture
def cli_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("COGWRIGHT_DB", str(tmp_path / "import.db"))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "ops")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")
    return tmp_path


def test_a_file_in_another_encoding_is_a_usage_error(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status, _ = _import(cli_env, "code,name\nCaf\xe9,Acme\n".encode("latin-1"))

    captured = capsys.readouterr()
    assert status == 2
    assert '"internal_error"' not in captured.err
    assert "UTF-8" in captured.err


def test_a_row_with_more_values_than_the_header_is_a_usage_error(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status, _ = _import(cli_env, b"code,name\nACME,Acme Water,extra\n")

    captured = capsys.readouterr()
    assert status == 2
    assert '"internal_error"' not in captured.err
    assert "row 1" in captured.err or "more values" in captured.err


def test_a_file_with_no_header_is_a_usage_error(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    status, _ = _import(cli_env, b"")

    captured = capsys.readouterr()
    assert status == 2
    assert "header" in captured.err
