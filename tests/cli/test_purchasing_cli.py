"""The purchasing commands: a supplier, an order, and the delivery."""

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
    monkeypatch.setenv("COGWRIGHT_ACTOR", "store")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")
    return database


def _json(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().out)


def _error(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().err)


def _part(capsys: pytest.CaptureFixture[str]) -> None:
    invoke(
        [
            "catalogue",
            "part-add",
            "--sku",
            "BRG-6205",
            "--name",
            "Ball bearing",
            "--class",
            "bearing",
            "--cost",
            "12.50",
            "--price",
            "21.00",
            "--stock",
            "10",
            "--json",
        ]
    )
    _json(capsys)


def test_a_supplier_an_order_and_a_delivery(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _part(capsys)
    assert (
        invoke(["purchase", "supplier-add", "--code", "SKF", "--name", "SKF Egypt", "--json"]) == 0
    )
    assert _json(capsys)["code"] == "SKF"
    assert invoke(["purchase", "suppliers"]) == 0
    assert "SKF" in capsys.readouterr().out

    assert invoke(["purchase", "order", "--supplier", "SKF", "--part", "BRG-6205:4", "--json"]) == 0
    order = _json(capsys)
    assert order["number"] == "PO-2026-00001"
    assert order["total"]["rendered"] == "50.00"
    assert invoke(["purchase", "orders", "--state", "ordered", "--json"]) == 0
    assert [row["number"] for row in _json(capsys)] == ["PO-2026-00001"]

    assert invoke(["purchase", "receive", "PO-2026-00001", "--json"]) == 0
    assert _json(capsys)["state"] == "received"
    assert invoke(["catalogue", "part-show", "BRG-6205", "--json"]) == 0
    assert _json(capsys)["stock_on_hand"] == 14

    assert invoke(["purchase", "receive", "PO-2026-00001"]) == 1
    assert "only an ordered delivery" in _error(capsys)["message"]


def test_a_bad_part_argument_is_refused(cli_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _part(capsys)
    invoke(["purchase", "supplier-add", "--code", "SKF", "--name", "SKF Egypt"])
    capsys.readouterr()
    assert invoke(["purchase", "order", "--supplier", "SKF", "--part", "BRG-6205"]) == 2
    assert _error(capsys)["error"] == "usage_error"
    assert invoke(["purchase", "order", "--supplier", "SKF", "--part", "BRG-6205:x"]) == 2
    assert _error(capsys)["error"] == "usage_error"


def test_an_empty_supplier_list_is_an_answer(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert invoke(["purchase", "suppliers"]) == 1
    assert _error(capsys)["error"] == "no_result"
    assert invoke(["purchase", "orders"]) == 1
    assert _error(capsys)["error"] == "no_result"


def test_an_order_reads_back_in_text_and_can_be_cancelled(
    cli_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _part(capsys)
    invoke(["purchase", "supplier-add", "--code", "SKF", "--name", "SKF Egypt", "--json"])
    _json(capsys)
    invoke(["purchase", "order", "--supplier", "SKF", "--part", "BRG-6205:2", "--json"])
    _json(capsys)

    assert invoke(["purchase", "orders"]) == 0
    assert "PO-2026-00001" in capsys.readouterr().out
    assert invoke(["purchase", "cancel", "PO-2026-00001"]) == 0
    assert "cancelled" in capsys.readouterr().out
    assert invoke(["purchase", "cancel", "PO-2026-00001"]) == 1
    assert "only an ordered delivery" in _error(capsys)["message"]
    assert invoke(["purchase", "suppliers", "--json"]) == 0
    assert [row["code"] for row in _json(capsys)] == ["SKF"]
