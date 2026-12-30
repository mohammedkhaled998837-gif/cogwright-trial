"""Instrument persistence: the paths the services depend on."""

from __future__ import annotations

import pytest

from cogwright.specs.enums import ToolKind
from cogwright.specs.errors import ConflictError, NotFoundError, ValidationError
from cogwright.specs.ids import new_id
from cogwright.specs.records.tooling import TOOL_PREFIX, Tool
from cogwright.store.database import Database
from cogwright.store.tooling import ToolRepository


@pytest.fixture
def tools(database: Database) -> ToolRepository:
    return ToolRepository(database)


def _tool(**overrides: object) -> Tool:
    fields: dict[str, object] = {
        "id": new_id(TOOL_PREFIX),
        "serial": "TW-001",
        "name": "Torque wrench",
        "kind": ToolKind.TORQUE_WRENCH,
        "calibration_months": 12,
        "calibrated_on": "2026-01-15T00:00:00.000Z",
        "created_at": "2026-03-04T05:06:07.890Z",
        "updated_at": "2026-03-04T05:06:07.890Z",
    }
    fields.update(overrides)
    return Tool(**fields)  # type: ignore[arg-type]


def test_tool_round_trip_and_lookups(tools: ToolRepository, database: Database) -> None:
    tool = _tool()
    with database.transaction():
        tools.add(tool)
    assert tools.get(tool.id) == tool
    assert tools.by_serial("TW-001") == tool
    assert tools.find_by_serial("NOPE") is None
    assert [entry.serial for entry in tools.list()] == ["TW-001"]


def test_a_missing_tool_is_not_found(tools: ToolRepository) -> None:
    with pytest.raises(NotFoundError, match="no such tool"):
        tools.get("tool_01HF7YAT00000G40R40M30E209")
    with pytest.raises(NotFoundError, match="no such tool"):
        tools.by_serial("NOPE")


def test_a_duplicate_serial_is_a_conflict(tools: ToolRepository, database: Database) -> None:
    with database.transaction():
        tools.add(_tool())
    with pytest.raises(ConflictError, match="already exists"), database.transaction():
        tools.add(_tool())


def test_listing_filters_by_kind_and_retirement(tools: ToolRepository, database: Database) -> None:
    with database.transaction():
        tools.add(_tool())
        tools.add(_tool(serial="DG-001", kind=ToolKind.DIAL_GAUGE, retired=True))
    assert [entry.serial for entry in tools.list()] == ["TW-001"]
    assert len(tools.list(include_retired=True)) == 2
    assert [entry.serial for entry in tools.list(kind=ToolKind.DIAL_GAUGE)] == []
    with pytest.raises(ValidationError, match="limit"):
        tools.list(limit=0)


def test_save_persists_a_calibration(tools: ToolRepository, database: Database) -> None:
    tool = _tool(calibrated_on=None)
    with database.transaction():
        tools.add(tool)
        saved = tools.save(_tool(id=tool.id, calibrated_on="2026-02-01T00:00:00.000Z"))
    assert saved.calibrated_on == "2026-02-01T00:00:00.000Z"
    assert tools.get(tool.id).calibrated_on == "2026-02-01T00:00:00.000Z"
