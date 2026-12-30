"""The collections commands through the command line: the board, the notice, the history."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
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


def _backdate(database: Path, days: int) -> None:
    """Push the invoice's due date into the past, so the real clock sees it as late."""
    due = (datetime.now(tz=timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE invoices SET due_at = ?", (due,))
        connection.commit()


def test_the_board_and_the_notice_on_a_late_invoice(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    number = support.invoiced(capsys)

    # A fresh invoice is on the board with nothing to send yet.
    assert invoke(["collections", "board", "--json"]) == 0
    board = _json(capsys)
    assert [row["invoice_number"] for row in board] == [number]
    assert board[0]["next_step"] is None
    assert board[0]["days_overdue"] == 0
    assert invoke(["collections", "board"]) == 0
    assert "waiting" in capsys.readouterr().out

    assert invoke(["collections", "chase", number]) == 1
    assert "not late enough" in _error(capsys)["message"]

    _backdate(cli_env, 40)
    assert invoke(["collections", "board", "--json"]) == 0
    late = _json(capsys)[0]
    assert late["days_overdue"] == 40
    assert late["bucket"] == "31-60"
    assert late["next_step"] == "second_notice"
    assert late["outstanding"]["rendered"] == "51.53"

    assert invoke(["collections", "chase", number, "--note", "rang the office", "--json"]) == 0
    chase = _json(capsys)
    assert chase["step_code"] == "second_notice"
    assert chase["days_overdue"] == 40
    assert chase["note"] == "rang the office"

    assert invoke(["collections", "chase", number]) == 1
    assert "already gone out" in _error(capsys)["message"]

    assert invoke(["collections", "board", "--json"]) == 0
    after = _json(capsys)[0]
    assert after["next_step"] is None
    assert after["last_chased_at"] is not None
    assert invoke(["collections", "board"]) == 0
    assert "chased" in capsys.readouterr().out

    assert invoke(["collections", "history", number, "--json"]) == 0
    history = _json(capsys)
    assert [row["step_code"] for row in history] == ["second_notice"]
    assert invoke(["collections", "history", number]) == 0
    assert "rang the office" in capsys.readouterr().out


def test_the_board_can_be_aged_against_another_day(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    support.invoiced(capsys)
    # The invoice falls due thirty days out, so this stands well past the escalation day.
    later = (datetime.now(tz=timezone.utc) + timedelta(days=130)).strftime("%Y-%m-%d")
    assert invoke(["collections", "board", "--as-of", later, "--json"]) == 0
    row = _json(capsys)[0]
    assert row["next_step"] == "escalation"
    assert row["bucket"] == "90+"
    assert invoke(["collections", "board", "--as-of", "the day before"]) == 2
    assert _error(capsys)["error"] == "validation_error"


def test_a_paid_invoice_leaves_the_board(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    number = support.invoiced(capsys)
    _backdate(cli_env, 40)
    assert invoke(["billing", "pay", number, "--amount", "51.53"]) == 0
    capsys.readouterr()
    assert invoke(["collections", "board"]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_an_empty_workshop_has_nothing_to_chase(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["collections", "board"]) == 1
    assert _error(capsys)["error"] == "no_result"
    assert invoke(["collections", "history", "INV-2026-00001"]) == 2
    assert _error(capsys)["error"] == "not_found"


def test_the_notice_reads_back_in_text(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    number = support.invoiced(capsys)
    _backdate(cli_env, 40)
    assert invoke(["collections", "board"]) == 0
    assert "second_notice" in capsys.readouterr().out
    assert invoke(["collections", "chase", number]) == 0
    sent = capsys.readouterr().out
    assert "second_notice" in sent
    assert "51.53" in sent


def test_history_on_an_invoice_nothing_was_sent_about(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    number = support.invoiced(capsys)
    assert invoke(["collections", "history", number]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_the_board_can_show_only_the_bills_that_need_a_notice(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The morning question is which bills have earned a notice nobody has sent."""
    number = support.invoiced(capsys)
    assert invoke(["collections", "board", "--due-only", "--json"]) == 1
    assert "no open receivables match" in _error(capsys)["message"]

    _backdate(cli_env, 40)
    assert invoke(["collections", "board", "--due-only", "--json"]) == 0
    assert [row["invoice_number"] for row in _json(capsys)] == [number]

    # Once the notice is recorded the bill drops off the list.
    assert invoke(["collections", "chase", number, "--json"]) == 0
    _json(capsys)
    assert invoke(["collections", "board", "--due-only", "--json"]) == 1

    # A floor takes the small balances out of the same list.
    assert invoke(["collections", "board", "--min-amount", "1000.00", "--json"]) == 1
    assert invoke(["collections", "board", "--min-amount", "1.00", "--json"]) == 0


def test_the_chase_report_counts_the_notices_by_month(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A month of chasing is the shop's effort, and the money it was about."""
    number = support.invoiced(capsys)
    assert invoke(["report", "chases", "--json"]) == 1
    assert "no notices were sent" in _error(capsys)["message"]

    _backdate(cli_env, 40)
    assert invoke(["collections", "chase", number, "--json"]) == 0
    _json(capsys)

    assert invoke(["report", "chases", "--json"]) == 0
    months = _json(capsys)
    assert len(months) == 1
    assert months[0]["notices"] == 1
    assert months[0]["invoices"] == 1
    assert months[0]["chased"] == "51.53"

    assert invoke(["report", "chases"]) == 0
    assert "NOTICES" in capsys.readouterr().out


def test_the_chase_report_can_name_the_account(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Four notices about one account is a different problem from one notice about four."""
    number = support.invoiced(capsys)
    _backdate(cli_env, 40)
    assert invoke(["collections", "chase", number, "--json"]) == 0
    _json(capsys)

    assert invoke(["report", "chases", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["notices"] == 1
    assert rows[0]["invoices"] == 1
    assert rows[0]["chased"] == "51.53"
    assert rows[0]["name"] == "Acme Water"

    assert invoke(["report", "chases", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "NOTICES" in printed
    assert "LAST" in printed


def test_the_chase_report_by_account_on_an_unchased_book(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shop that has chased nobody says so, in the same words the month report uses."""
    support.invoiced(capsys)
    assert invoke(["report", "chases", "--by-customer", "--json"]) == 1
    assert _error(capsys)["message"] == "no notices were sent in that window"


def test_the_board_can_name_the_account(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The person making the calls rings accounts, not invoices."""
    number = support.invoiced(capsys)
    _backdate(cli_env, 20)

    assert invoke(["collections", "board", "--by-customer", "--json"]) == 0
    rows = _json(capsys)
    assert [row["customer"] for row in rows] == ["ACME"]
    assert rows[0]["invoices"] == 1
    assert rows[0]["oldest_days"] >= 20
    assert rows[0]["due_notices"] == 1
    assert rows[0]["last_chased_at"] is None

    assert invoke(["collections", "board", "--by-customer"]) == 0
    printed = capsys.readouterr().out
    assert "NOTICES DUE" in printed
    assert "ACME" in printed

    # Once the notice goes out, the account owes the money but nothing is waiting to be sent.
    assert invoke(["collections", "chase", number, "--json"]) == 0
    _json(capsys)
    assert invoke(["collections", "board", "--by-customer", "--due-only", "--json"]) == 1
    assert _error(capsys)["message"] == "no open receivables match"


def test_the_board_by_account_takes_a_floor(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The floor is the account's total, so a small account stays out of the call list."""
    support.invoiced(capsys)
    _backdate(cli_env, 20)

    assert invoke(["collections", "board", "--by-customer", "--min-amount", "1.00", "--json"]) == 0
    assert [row["customer"] for row in _json(capsys)] == ["ACME"]
    assert invoke(["collections", "board", "--by-customer", "--min-amount", "9999.00"]) == 1


def test_the_board_by_account_on_a_shop_that_is_owed_nothing(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nothing open says so, in the same words the invoice board uses."""
    assert invoke(["collections", "board", "--by-customer", "--json"]) == 1
    assert _error(capsys)["message"] == "no open receivables match"
