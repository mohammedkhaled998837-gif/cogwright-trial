"""Condition readings and the units they flag, through the command line."""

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


def _unit(capsys: pytest.CaptureFixture[str]) -> None:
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


def test_a_reading_is_recorded_and_judged(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    assert (
        invoke(
            [
                "condition",
                "record",
                "SN-1",
                "--kind",
                "vibration_velocity",
                "--value",
                "6.2",
                "--on",
                "2026-03-03",
                "--note",
                "noisy bearing",
                "--json",
            ]
        )
        == 0
    )
    reading = _json(capsys)
    assert reading["kind"] == "vibration_velocity"
    assert reading["value"] == 6.2


def test_history_lists_what_was_recorded(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _unit(capsys)
    invoke(
        [
            "condition",
            "record",
            "SN-1",
            "--kind",
            "vibration_velocity",
            "--value",
            "3.1",
            "--on",
            "2026-03-01",
            "--json",
        ]
    )
    _json(capsys)
    invoke(
        [
            "condition",
            "record",
            "SN-1",
            "--kind",
            "vibration_velocity",
            "--value",
            "6.2",
            "--on",
            "2026-03-03",
            "--json",
        ]
    )
    _json(capsys)
    assert invoke(["condition", "history", "SN-1", "--json"]) == 0
    rows = _json(capsys)
    assert [row["value"] for row in rows] == [6.2, 3.1]
    assert invoke(["condition", "history", "SN-1", "--kind", "shaft_runout"]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_a_reading_finer_than_a_thousandth_is_refused(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    assert (
        invoke(
            [
                "condition",
                "record",
                "SN-1",
                "--kind",
                "vibration_velocity",
                "--value",
                "6.2001",
                "--on",
                "2026-03-03",
            ]
        )
        == 2
    )
    assert "thousandth" in _error(capsys)["message"]


def test_a_negative_reading_is_refused(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _unit(capsys)
    assert (
        invoke(
            [
                "condition",
                "record",
                "SN-1",
                "--kind",
                "vibration_velocity",
                "--value",
                "-1",
                "--on",
                "2026-03-03",
            ]
        )
        == 2
    )
    assert "negative" in _error(capsys)["message"]


def test_an_unknown_unit_is_a_lookup_failure(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    assert invoke(["condition", "history", "SN-404"]) == 1
    assert _error(capsys)["error"] == "rule_violation"


def test_status_reports_the_units_at_risk(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    assert invoke(["condition", "status"]) == 1
    assert _error(capsys)["error"] == "no_result"
    invoke(
        [
            "condition",
            "record",
            "SN-1",
            "--kind",
            "vibration_velocity",
            "--value",
            "9",
            "--on",
            "2026-03-03",
            "--json",
        ]
    )
    _json(capsys)
    assert invoke(["condition", "status", "--json"]) == 0
    flagged = _json(capsys)
    assert flagged[0]["serial"] == "SN-1"
    assert flagged[0]["level"] == "alarm"


def test_a_trend_shows_the_drift(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _unit(capsys)
    for day, value in (("2026-01-01", "3.0"), ("2026-03-01", "5.8")):
        invoke(
            [
                "condition",
                "record",
                "SN-1",
                "--kind",
                "vibration_velocity",
                "--value",
                value,
                "--on",
                day,
                "--json",
            ]
        )
        _json(capsys)
    assert invoke(["condition", "trend", "SN-1", "--kind", "vibration_velocity", "--json"]) == 0
    trend = _json(capsys)
    assert [row["value"] for row in trend["readings"]] == [3.0, 5.8]
    assert trend["change"] == 2.8
    assert trend["rising"] is True

    assert invoke(["condition", "trend", "SN-1", "--kind", "shaft_runout"]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_stale_reports_the_units_that_have_gone_quiet(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    assert invoke(["condition", "stale"]) == 1
    assert _error(capsys)["error"] == "no_result"
    invoke(
        [
            "condition",
            "record",
            "SN-1",
            "--kind",
            "vibration_velocity",
            "--value",
            "2.0",
            "--on",
            "2026-03-03",
            "--json",
        ]
    )
    _json(capsys)
    assert invoke(["condition", "stale", "--days", "1", "--json"]) == 0
    stale = _json(capsys)
    assert stale[0]["serial"] == "SN-1"
    assert stale[0]["newest"].startswith("2026-03-03")


def test_the_text_renderings_show_the_readings_and_the_flagged_units(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    assert (
        invoke(
            [
                "condition",
                "record",
                "SN-1",
                "--kind",
                "vibration_velocity",
                "--value",
                "8.4",
                "--on",
                "2026-03-03",
                "--note",
                "drive end",
            ]
        )
        == 0
    )
    recorded = capsys.readouterr().out
    assert "vibration_velocity" in recorded
    assert "alarm" in recorded
    assert "drive end" in recorded

    assert invoke(["condition", "history", "SN-1"]) == 0
    history = capsys.readouterr().out
    assert "8.4" in history

    assert invoke(["condition", "trend", "SN-1", "--kind", "vibration_velocity"]) == 0
    trend = capsys.readouterr().out
    assert "1 readings" in trend

    assert invoke(["condition", "status"]) == 0
    status = capsys.readouterr().out
    assert "SN-1" in status
    assert "vibration_velocity" in status


def test_stale_renders_a_table_when_it_has_something_to_report(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    invoke(
        [
            "condition",
            "record",
            "SN-1",
            "--kind",
            "bearing_temperature",
            "--value",
            "70",
            "--on",
            "2026-03-03",
            "--json",
        ]
    )
    _json(capsys)
    assert invoke(["condition", "stale", "--days", "1"]) == 0
    table = capsys.readouterr().out
    assert "SN-1" in table
    assert "2026-03-03" in table


def test_the_condition_report_counts_per_customer(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    assert invoke(["report", "condition"]) == 1
    assert _error(capsys)["error"] == "no_result"
    invoke(
        [
            "condition",
            "record",
            "SN-1",
            "--kind",
            "vibration_velocity",
            "--value",
            "8.4",
            "--on",
            "2026-03-03",
            "--json",
        ]
    )
    _json(capsys)
    assert invoke(["report", "condition", "--json"]) == 0
    report = _json(capsys)
    assert report[0]["customer"] == "ACME"
    assert report[0]["at_alarm"] == 1
    assert report[0]["at_risk_in_warranty"] == 0
    assert invoke(["report", "condition"]) == 0
    assert "ACME" in capsys.readouterr().out


def test_a_reading_can_name_the_job_it_was_taken_under(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    assert invoke(["work-order", "open", "--unit", "SN-1", "--json"]) == 0
    number = str(_json(capsys)["number"])
    assert (
        invoke(
            [
                "condition",
                "record",
                "SN-1",
                "--kind",
                "vibration_velocity",
                "--value",
                "5.2",
                "--on",
                "2026-03-03",
                "--work-order",
                number,
                "--json",
            ]
        )
        == 0
    )
    reading = _json(capsys)
    assert reading["work_order_id"]
    assert invoke(["condition", "history", "SN-1", "--json"]) == 0
    assert _json(capsys)[0]["work_order_id"] == reading["work_order_id"]


def test_the_job_lists_the_readings_taken_under_it(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    assert invoke(["work-order", "open", "--unit", "SN-1", "--json"]) == 0
    number = str(_json(capsys)["number"])
    assert invoke(["work-order", "readings", number]) == 1
    assert _error(capsys)["error"] == "no_result"
    invoke(
        [
            "condition",
            "record",
            "SN-1",
            "--kind",
            "vibration_velocity",
            "--value",
            "5.2",
            "--on",
            "2026-03-03",
            "--work-order",
            number,
            "--json",
        ]
    )
    _json(capsys)
    assert invoke(["work-order", "readings", number, "--json"]) == 0
    assert _json(capsys)[0]["kind"] == "vibration_velocity"
    assert invoke(["work-order", "readings", number]) == 0
    assert "vibration_velocity" in capsys.readouterr().out


def test_a_job_shows_its_recorded_history(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    invoke(["work-order", "open", "--unit", "SN-1", "--json"])
    number = str(_json(capsys)["number"])
    assert invoke(["work-order", "history", number, "--json"]) == 0
    entries = _json(capsys)
    assert entries[0]["action"] == "work_order.open"
    assert invoke(["work-order", "history", number]) == 0
    assert "work_order.open" in capsys.readouterr().out
    assert invoke(["work-order", "history", "WO-2026-09999"]) == 2
    assert _error(capsys)["error"] == "not_found"


def test_a_machine_history_lists_its_jobs(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _unit(capsys)
    assert invoke(["equipment", "history", "SN-1", "--json"]) == 0
    empty = _json(capsys)
    assert empty["serial"] == "SN-1"
    assert empty["jobs"] == []
    invoke(["work-order", "open", "--unit", "SN-1", "--json"])
    number = str(_json(capsys)["number"])
    assert invoke(["equipment", "history", "SN-1", "--json"]) == 0
    history = _json(capsys)
    assert [job["number"] for job in history["jobs"]] == [number]
    assert invoke(["equipment", "history", "SN-1"]) == 0
    out = capsys.readouterr().out
    assert number in out
    assert "has run" in out


def test_the_condition_report_can_count_per_site(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Which plant is the problem, through the parser."""
    _unit(capsys)
    assert invoke(["report", "condition", "--by-site", "--json"]) == 1
    assert _error(capsys)["error"] == "no_result"
    invoke(
        [
            "condition",
            "record",
            "SN-1",
            "--kind",
            "vibration_velocity",
            "--value",
            "8.4",
            "--on",
            "2026-03-03",
            "--json",
        ]
    )
    _json(capsys)

    assert invoke(["report", "condition", "--by-site", "--json"]) == 0
    report = _json(capsys)
    assert report[0]["customer"] == "ACME"
    assert report[0]["site"] == "MAIN"
    assert report[0]["at_alarm"] == 1
    assert report[0]["monitored"] == 1

    assert invoke(["report", "condition", "--by-site"]) == 0
    printed = capsys.readouterr().out
    assert "SITE" in printed
    assert "AT ALARM" in printed


def test_the_condition_report_can_count_per_model(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A model that keeps tripping, read across every site it stands on."""
    _unit(capsys)
    assert invoke(["report", "condition", "--by-model", "--json"]) == 1
    assert _error(capsys)["error"] == "no_result"
    invoke(
        [
            "condition",
            "record",
            "SN-1",
            "--kind",
            "vibration_velocity",
            "--value",
            "8.4",
            "--on",
            "2026-03-03",
            "--json",
        ]
    )
    _json(capsys)

    assert invoke(["report", "condition", "--by-model", "--json"]) == 0
    report = _json(capsys)
    assert report[0]["model"] == "NK-65"
    assert report[0]["monitored"] == 1
    assert report[0]["at_alarm"] == 1

    assert invoke(["report", "condition", "--by-model"]) == 0
    printed = capsys.readouterr().out
    assert "MODEL" in printed
    assert "AT ALARM" in printed

    assert invoke(["report", "condition", "--by-model", "--by-site"]) == 2
    assert _error(capsys)["message"] == "pick one board: --by-site or --by-model"
