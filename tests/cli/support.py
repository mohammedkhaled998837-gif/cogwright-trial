"""The workshop a command-line test needs, built once instead of in every test file.

Four test modules carried their own copy of the same sixty lines: a customer, a site, a model,
a unit and a job walked to the state the test needed. Copies drift, and a change to a command's
options meant four edits. The builders here run the same commands through the real parser, so a
test that uses them still exercises the surface an operator types.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from cogwright.cli.main import invoke


def json_out(capsys: pytest.CaptureFixture[str]) -> Any:
    """The JSON a command wrote to stdout."""
    return json.loads(capsys.readouterr().out)


def error_out(capsys: pytest.CaptureFixture[str]) -> Any:
    """The error document a command wrote to stderr."""
    return json.loads(capsys.readouterr().err)


def _account(capsys: pytest.CaptureFixture[str]) -> str:
    """A customer with one site, one model and one unit, and the unit's serial."""
    invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"])
    json_out(capsys)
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
    site = str(json_out(capsys)["id"])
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
    json_out(capsys)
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
    json_out(capsys)
    invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00", "--json"])
    json_out(capsys)
    return "SN-1"


def diagnosed(capsys: pytest.CaptureFixture[str]) -> str:
    """A job at diagnosis on a fresh account, by its number."""
    serial = _account(capsys)
    invoke(["work-order", "open", "--unit", serial, "--fault", "noisy", "--json"])
    order = str(json_out(capsys)["number"])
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
    json_out(capsys)
    invoke(["work-order", "diagnose", order, "--json"])
    json_out(capsys)
    return order


def invoiced(capsys: pytest.CaptureFixture[str]) -> str:
    """A released job with one hour of labour, invoiced, by its invoice number."""
    order = diagnosed(capsys)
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
    json_out(capsys)
    invoke(["billing", "quote", order, "--json"])
    json_out(capsys)
    invoke(["billing", "accept", order, "--json"])
    json_out(capsys)
    for state in ("in_progress", "inspection", "released"):
        invoke(["work-order", "move", order, "--to", state, "--json"])
        json_out(capsys)
    invoke(["billing", "invoice", order, "--json"])
    return str(json_out(capsys)["number"])
