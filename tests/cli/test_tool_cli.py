"""The instrument register and the release gate, through the command line."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from cogwright.cli.main import invoke


@pytest.fixture
def cli_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    database = tmp_path / "cogwright.db"
    monkeypatch.setenv("COGWRIGHT_DB", str(database))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "ops")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")
    return database


def _json(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().out)


def _error(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().err)


def _job(capsys: pytest.CaptureFixture[str]) -> str:
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    _json(capsys)
    invoke(
        [
            "site",
            "create",
            "--customer",
            "ACME",
            "--code",
            "MAIN",
            "--name",
            "Main",
            "--country",
            "EG",
            "--json",
        ]
    )
    site = _json(capsys)
    invoke(
        [
            "equipment",
            "model-register",
            "--manufacturer",
            "Grundfos",
            "--model-code",
            "NK-65",
            "--service-interval",
            "4000",
            "--json",
        ]
    )
    _json(capsys)
    invoke(
        [
            "equipment",
            "unit-register",
            "--model",
            "NK-65",
            "--site",
            site["id"],
            "--serial",
            "SN-1",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["work-order", "open", "--unit", "SN-1", "--json"])
    number = str(_json(capsys)["number"])
    invoke(
        [
            "work-order",
            "finding",
            number,
            "--code",
            "bearing_wear",
            "--severity",
            "major",
            "--description",
            "rough",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["work-order", "diagnose", number, "--json"])
    _json(capsys)
    return number


def test_the_instrument_register(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert invoke(["tool", "list"]) == 1
    assert _error(capsys)["error"] == "no_result"

    assert (
        invoke(
            [
                "tool",
                "register",
                "--serial",
                "TW-001",
                "--name",
                "Torque wrench",
                "--kind",
                "torque_wrench",
                "--calibration-months",
                "12",
                "--json",
            ]
        )
        == 0
    )
    tool = _json(capsys)
    assert tool["serial"] == "TW-001"
    assert tool["calibration_due_on"] is None

    assert invoke(["tool", "calibrate", "TW-001", "--on", "2026-01-15", "--json"]) == 0
    assert _json(capsys)["calibration_due_on"] == "2027-01-15T00:00:00.000Z"

    assert invoke(["tool", "list"]) == 0
    assert "TW-001" in capsys.readouterr().out
    assert invoke(["tool", "list", "--json"]) == 0
    assert _json(capsys)[0]["kind"] == "torque_wrench"

    assert invoke(["tool", "retire", "TW-001", "--json"]) == 0
    assert _json(capsys)["retired"] is True
    assert invoke(["tool", "list"]) == 1
    assert _error(capsys)["error"] == "no_result"
    assert invoke(["tool", "list", "--all"]) == 0
    assert "TW-001" in capsys.readouterr().out


def test_the_release_gate_on_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    number = _job(capsys)
    invoke(
        [
            "tool",
            "register",
            "--serial",
            "VM-001",
            "--name",
            "Vibration meter",
            "--kind",
            "vibration_meter",
            "--calibration-months",
            "12",
        ]
    )
    capsys.readouterr()
    assert (
        invoke(["work-order", "tool", number, "--tool", "VM-001", "--on", "2026-03-03", "--json"])
        == 0
    )
    assert _json(capsys)["used_on"] == "2026-03-03T00:00:00.000Z"

    assert invoke(["tool", "uses", number, "--json"]) == 0
    uses = _json(capsys)
    assert len(uses["uses"]) == 1
    assert [row["serial"] for row in uses["out_of_calibration"]] == ["VM-001"]

    assert invoke(["tool", "uses", number]) == 0
    table = capsys.readouterr().out
    assert "VM-001" in table
    assert "no" in table.splitlines()[-1]

    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"])
    invoke(
        [
            "billing",
            "labour",
            number,
            "--technician",
            "tech",
            "--class",
            "standard",
            "--hours",
            "1",
            "--on",
            "2026-03-03",
        ]
    )
    invoke(["billing", "quote", number])
    invoke(["billing", "accept", number])
    invoke(["work-order", "move", number, "--to", "in_progress"])
    invoke(["work-order", "move", number, "--to", "inspection"])
    capsys.readouterr()
    assert invoke(["work-order", "move", number, "--to", "released"]) == 1
    error = _error(capsys)
    assert error["error"] == "rule_violation"
    assert error["context"]["instruments"][0]["serial"] == "VM-001"

    assert invoke(["tool", "calibrate", "VM-001", "--on", "2026-03-01"]) == 0
    capsys.readouterr()
    assert invoke(["work-order", "move", number, "--to", "released", "--json"]) == 0
    assert _json(capsys)["state"] == "released"


def test_uses_on_a_job_without_instruments(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    number = _job(capsys)
    assert invoke(["tool", "uses", number]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_calibration_due_lists_the_instruments_about_to_lapse(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["tool", "due"]) == 1
    assert _error(capsys)["error"] == "no_result"
    invoke(
        [
            "tool",
            "register",
            "--serial",
            "TW-001",
            "--name",
            "Torque wrench",
            "--kind",
            "torque_wrench",
            "--calibration-months",
            "12",
            "--json",
        ]
    )
    _json(capsys)
    # The command runs on the system clock, so the date is computed from today: a
    # calibration eleven and a half months old lapses inside the next thirty days.
    from datetime import datetime, timedelta, timezone

    today = datetime.now(tz=timezone.utc).date()
    almost_a_year_ago = (today - timedelta(days=355)).isoformat()
    invoke(["tool", "calibrate", "TW-001", "--on", almost_a_year_ago, "--json"])
    _json(capsys)
    assert invoke(["tool", "due", "--within-days", "30", "--json"]) == 0
    due = _json(capsys)
    assert due[0]["serial"] == "TW-001"
    assert invoke(["tool", "due", "--within-days", "30"]) == 0
    assert "TW-001" in capsys.readouterr().out


def test_the_calibration_history_of_an_instrument(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The dates an assessor asks for, newest first, through the command."""
    invoke(
        [
            "tool",
            "register",
            "--serial",
            "TW-001",
            "--name",
            "Torque wrench",
            "--kind",
            "torque_wrench",
            "--calibration-months",
            "12",
            "--json",
        ]
    )
    capsys.readouterr()

    assert invoke(["tool", "history", "TW-001"]) == 1
    assert _error(capsys)["error"] == "no_result"

    invoke(["tool", "calibrate", "TW-001", "--on", "2025-01-15", "--json"])
    invoke(["tool", "calibrate", "TW-001", "--on", "2026-01-15", "--json"])
    capsys.readouterr()

    assert invoke(["tool", "history", "TW-001", "--json"]) == 0
    entries = _json(capsys)
    assert [entry["calibrated_on"] for entry in entries] == ["2026-01-15", "2025-01-15"]
    assert entries[0]["due_on"] == "2027-01-15T00:00:00.000Z"
    assert entries[0]["actor"] == "ops"

    assert invoke(["tool", "history", "TW-001"]) == 0
    printed = capsys.readouterr().out
    assert "VALID UNTIL" in printed
    assert "2027-01-15" in printed


def test_the_due_list_can_be_read_by_kind(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One line per kind of instrument, through the command, with the serials behind the count."""
    invoke(
        [
            "tool",
            "register",
            "--serial",
            "TW-001",
            "--name",
            "Torque wrench",
            "--kind",
            "torque_wrench",
            "--calibration-months",
            "12",
            "--json",
        ]
    )
    invoke(["tool", "calibrate", "TW-001", "--on", "2026-01-15", "--json"])
    capsys.readouterr()

    assert invoke(["tool", "due", "--within-days", "365", "--by-kind", "--json"]) == 0
    rows = _json(capsys)
    assert [row["kind"] for row in rows] == ["torque_wrench"]
    assert rows[0]["tools"] == 1
    assert rows[0]["serials"] == ["TW-001"]

    assert invoke(["tool", "due", "--within-days", "365", "--by-kind"]) == 0
    printed = capsys.readouterr().out
    assert "INSTRUMENTS" in printed
    assert "TW-001" in printed

    assert invoke(["tool", "due", "--within-days", "0", "--by-kind"]) == 1
