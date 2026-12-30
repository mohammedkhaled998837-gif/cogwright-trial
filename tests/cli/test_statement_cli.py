"""The statement of account from the command line."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.cli import support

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


def _account(capsys: pytest.CaptureFixture[str]) -> str:
    """An account with one invoiced job, by the invoice number the statement reports on."""
    return support.invoiced(capsys)


def test_a_statement_shows_the_invoice_and_the_payment(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    number = _account(capsys)
    assert invoke(["billing", "pay", number, "--amount", "25.38", "--json"]) == 0
    _json(capsys)

    assert invoke(["customer", "statement", "ACME", "--json"]) == 0
    statement = _json(capsys)
    assert statement["customer_code"] == "ACME"
    assert [line["kind"] for line in statement["lines"]] == ["invoice", "payment"]
    assert statement["invoiced"]["rendered"] == "51.53"
    assert statement["paid"]["rendered"] == "25.38"
    assert statement["outstanding"]["rendered"] == "26.15"
    assert statement["lines"][1]["balance"]["rendered"] == "26.15"

    assert invoke(["customer", "statement", "ACME"]) == 0
    text = capsys.readouterr().out
    assert number in text
    assert "owing 26.15" in text


def test_a_statement_since_a_later_date_opens_at_the_balance(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    number = _account(capsys)
    assert invoke(["billing", "pay", number, "--amount", "25.38", "--json"]) == 0
    _json(capsys)
    assert invoke(["customer", "statement", "ACME", "--since", "2999-01-01", "--json"]) == 0
    statement = _json(capsys)
    assert statement["lines"] == []
    assert statement["opening"]["rendered"] == "26.15"
    assert statement["outstanding"]["rendered"] == "26.15"
    assert invoke(["customer", "statement", "ACME", "--since", "2999-01-01"]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_a_statement_with_a_bad_date_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _account(capsys)
    assert invoke(["customer", "statement", "ACME", "--since", "yesterday"]) == 2
    assert _error(capsys)["error"] == "validation_error"


def test_a_statement_says_what_was_written_off_and_what_came_back(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The question a customer asks about a balance is answered on the last two lines."""
    number = _account(capsys)
    assert invoke(["billing", "write-off", number, "--reason", "gone"]) == 0
    capsys.readouterr()
    assert invoke(["billing", "pay", number, "--amount", "5.00", "--json"]) == 0
    _json(capsys)

    assert invoke(["customer", "statement", "ACME", "--json"]) == 0
    statement = _json(capsys)
    assert statement["write_offs"] == 1
    assert statement["recoveries"] == 1
    assert statement["given_up"]["rendered"] == "46.53"
    assert statement["came_back"]["rendered"] == "5.00"

    assert invoke(["customer", "statement", "ACME"]) == 0
    text = capsys.readouterr().out
    assert "written off 46.53 on 1 bill(s)" in text
    assert "recovered 5.00 on 1" in text


def test_a_plain_statement_prints_no_write_off_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _account(capsys)
    assert invoke(["customer", "statement", "ACME"]) == 0
    assert "written off" not in capsys.readouterr().out


def test_a_statement_can_be_read_as_it_stood_on_a_past_day(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    number = _account(capsys)
    assert invoke(["billing", "pay", number, "--amount", "25.38", "--json"]) == 0
    _json(capsys)

    assert invoke(["customer", "statement", "ACME", "--json"]) == 0
    assert _json(capsys)["paid"]["rendered"] == "25.38"

    # The command line runs on the real clock, so a day before it excludes everything.
    assert invoke(["customer", "statement", "ACME", "--as-of", "2000-01-01", "--json"]) == 0
    past = _json(capsys)
    assert past["lines"] == []
    assert past["outstanding"]["rendered"] == "0.00"
    assert past["as_of"] == "2000-01-01"

    assert (
        invoke(
            [
                "customer",
                "statement",
                "ACME",
                "--since",
                "2026-01-01",
                "--as-of",
                "2000-01-01",
                "--json",
            ]
        )
        == 2
    )


def test_a_statement_can_be_written_to_a_csv_file(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """The file a customer's bookkeeper keeps, with the opening balance and the totals."""
    import csv

    number = _account(capsys)
    assert invoke(["billing", "pay", number, "--amount", "10.00", "--json"]) == 0
    _json(capsys)

    target = tmp_path / "statement.csv"
    assert invoke(["customer", "statement", "ACME", "--to", str(target)]) == 0
    assert "wrote the statement for ACME" in capsys.readouterr().out

    rows = list(csv.DictReader(target.read_text().splitlines()))
    assert rows[0]["when"] == "opening"
    assert rows[-1]["when"] == "total"
    assert [row["kind"] for row in rows[1:-1]] == ["invoice", "payment"]
    assert rows[-1]["credit"] == "10.00"
    assert float(rows[-1]["balance"]) == float(rows[-1]["debit"]) - float(rows[-1]["credit"])


def test_a_statement_file_is_written_beside_its_target(
    cli_env: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """No half-written file is left behind when the target cannot be written."""
    number = _account(capsys)
    assert invoke(["billing", "pay", number, "--amount", "1.00", "--json"]) == 0
    _json(capsys)

    target = tmp_path / "missing" / "statement.csv"
    assert invoke(["customer", "statement", "ACME", "--to", str(target)]) == 2
    assert not (tmp_path / "missing").exists()
    assert [path.name for path in tmp_path.iterdir() if path.name.startswith(".")] == []


def test_a_statement_can_be_read_over_a_window(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The month the account is being asked about, with the window named under the table."""
    number = _account(capsys)
    assert invoke(["billing", "pay", number, "--amount", "10.00", "--json"]) == 0
    _json(capsys)

    assert invoke(["customer", "statement", "ACME", "--since", "2020-01-01"]) == 0
    printed = capsys.readouterr().out
    assert "window 2020-01-01 to today" in printed

    assert (
        invoke(["customer", "statement", "ACME", "--since", "2020-01-01", "--until", "2999-01-01"])
        == 0
    )
    assert "window 2020-01-01 to 2999-01-01" in capsys.readouterr().out


def test_a_statement_until_a_past_day_holds_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A window that closed before the account moved anything has nothing to show."""
    number = _account(capsys)
    assert invoke(["billing", "pay", number, "--amount", "10.00", "--json"]) == 0
    _json(capsys)

    assert invoke(["customer", "statement", "ACME", "--until", "2020-01-01", "--json"]) == 0
    payload = _json(capsys)
    assert payload["lines"] == []
    assert payload["until"] == "2020-01-01"
    assert payload["outstanding"]["minor"] == 0


def test_a_statement_window_that_ends_before_it_starts_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A window with no days in it is a mistake, and the refusal says which one."""
    _account(capsys)
    assert (
        invoke(["customer", "statement", "ACME", "--since", "2026-04-01", "--until", "2026-03-01"])
        == 2
    )
    assert "the window ends before it starts" in _error(capsys)["message"]
