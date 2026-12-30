"""The credit limit at the command line: setting it, clearing it, and the invoice it stops."""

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
    monkeypatch.setenv("COGWRIGHT_TAX_RATE_BP", "1450")
    return database


def _json(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().out)


def _error(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().err)


def _account(capsys: pytest.CaptureFixture[str]) -> str:
    """A customer, a site, a model, one unit and the standard rate; returns the site id."""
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
    site = _json(capsys)["id"]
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
            site,
            "--serial",
            "SN-1",
            "--commissioned",
            "2023-01-01",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00", "--json"])
    _json(capsys)
    return str(site)


def _prepare_job(capsys: pytest.CaptureFixture[str], unit: str) -> str:
    """Open, diagnose, quote, accept and release one job, leaving the invoice to the caller."""
    invoke(["work-order", "open", "--unit", unit, "--fault", "noisy", "--json"])
    order = _json(capsys)["number"]
    invoke(
        [
            "work-order",
            "finding",
            order,
            "--code",
            "bearing_wear",
            "--severity",
            "major",
            "--description",
            "rough bearing",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["work-order", "diagnose", order, "--json"])
    _json(capsys)
    invoke(
        [
            "billing",
            "labour",
            order,
            "--technician",
            "tech.ahmed",
            "--class",
            "standard",
            "--hours",
            "1",
            "--on",
            "2026-03-03",
            "--json",
        ]
    )
    _json(capsys)
    invoke(["billing", "quote", order, "--json"])
    _json(capsys)
    invoke(["billing", "accept", order, "--json"])
    _json(capsys)
    for state in ("in_progress", "inspection", "released"):
        invoke(["work-order", "move", order, "--to", state, "--json"])
        _json(capsys)
    return str(order)


def _bill_a_job(capsys: pytest.CaptureFixture[str], unit: str = "SN-1") -> str:
    """A whole job on one unit, billed."""
    order = _prepare_job(capsys, unit)
    invoke(["billing", "invoice", order, "--json"])
    return str(_json(capsys)["number"])


def test_a_limit_is_set_shown_and_cleared(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _account(capsys)
    assert invoke(["customer", "show", "ACME", "--json"]) == 0
    assert _json(capsys)["credit_limit"] is None

    assert invoke(["customer", "credit-limit", "ACME", "--amount", "80.00", "--json"]) == 0
    assert _json(capsys)["credit_limit"]["rendered"] == "80.00"
    assert invoke(["customer", "show", "ACME"]) == 0
    assert "80.00" in capsys.readouterr().out

    assert invoke(["customer", "credit-limit", "ACME", "--none", "--json"]) == 0
    assert _json(capsys)["credit_limit"] is None
    assert invoke(["customer", "show", "ACME"]) == 0
    assert "none" in capsys.readouterr().out


def test_the_limit_has_to_be_given_one_way_or_the_other(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _account(capsys)
    assert invoke(["customer", "credit-limit", "ACME"]) == 2
    assert _error(capsys)["error"] == "usage_error"
    assert invoke(["customer", "credit-limit", "ACME", "--amount", "80.00", "--none"]) == 2
    assert _error(capsys)["error"] == "usage_error"


def test_the_invoice_past_the_limit_is_refused_at_the_command_line(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    site = _account(capsys)
    assert invoke(["customer", "credit-limit", "ACME", "--amount", "80.00", "--json"]) == 0
    _json(capsys)
    assert _bill_a_job(capsys) == "INV-2026-00001"
    invoke(
        [
            "equipment",
            "unit-register",
            "--model",
            "NK-65",
            "--site",
            site,
            "--serial",
            "SN-2",
            "--commissioned",
            "2023-01-01",
        ]
    )
    capsys.readouterr()
    order = _prepare_job(capsys, "SN-2")
    assert invoke(["billing", "invoice", order]) == 1
    error = _error(capsys)
    assert "past its credit limit" in error["message"]
    assert error["context"]["open_balance"] == "51.53"
