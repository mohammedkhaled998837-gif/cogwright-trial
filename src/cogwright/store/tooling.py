"""Instruments and the jobs they were used on."""

from __future__ import annotations

import sqlite3

from cogwright.specs.enums import ToolKind
from cogwright.specs.errors import ConflictError, NotFoundError, StorageError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.records.tooling import TOOL_PREFIX, Tool, ToolUse
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error

_TOOL_COLUMNS = (
    "id, serial, name, kind, calibrated_on, calibration_months, retired, created_at, updated_at"
)
_USE_COLUMNS = "id, work_order_id, tool_id, used_on, recorded_at, recorded_by"


def tool_from_row(row: sqlite3.Row) -> Tool:
    calibrated = row["calibrated_on"]
    return Tool(
        id=str(row["id"]),
        serial=str(row["serial"]),
        name=str(row["name"]),
        kind=ToolKind(str(row["kind"])),
        calibration_months=int(row["calibration_months"]),
        calibrated_on=None if calibrated is None else str(calibrated),
        retired=bool(row["retired"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def tool_use_from_row(row: sqlite3.Row) -> ToolUse:
    return ToolUse(
        id=str(row["id"]),
        work_order_id=str(row["work_order_id"]),
        tool_id=str(row["tool_id"]),
        used_on=str(row["used_on"]),
        recorded_at=str(row["recorded_at"]),
        recorded_by=str(row["recorded_by"]),
    )


class ToolRepository:
    """Reads and writes the `tools` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, tool: Tool) -> Tool:
        try:
            self._database.execute(
                "INSERT INTO tools (id, serial, name, kind, calibrated_on, calibration_months, "
                "retired, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    tool.id,
                    tool.serial,
                    tool.name,
                    tool.kind.value,
                    tool.calibrated_on,
                    tool.calibration_months,
                    int(tool.retired),
                    tool.created_at,
                    tool.updated_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="tool", detail=f"serial {tool.serial}"
            ) from failure
        return tool

    def get(self, tool_id: str) -> Tool:
        parse_id(tool_id, TOOL_PREFIX)
        row = self._database.query_one(
            "SELECT id, serial, name, kind, calibrated_on, calibration_months, retired, "
            "created_at, updated_at FROM tools WHERE id = ?",
            (tool_id,),
        )
        if row is None:
            raise NotFoundError("no such tool", tool_id=tool_id)
        return tool_from_row(row)

    def by_serial(self, serial: str) -> Tool:
        row = self._database.query_one(
            "SELECT id, serial, name, kind, calibrated_on, calibration_months, retired, "
            "created_at, updated_at FROM tools WHERE serial = ?",
            (serial.strip(),),
        )
        if row is None:
            raise NotFoundError("no such tool", serial=serial)
        return tool_from_row(row)

    def find_by_serial(self, serial: str) -> Tool | None:
        row = self._database.query_one(
            "SELECT id, serial, name, kind, calibrated_on, calibration_months, retired, "
            "created_at, updated_at FROM tools WHERE serial = ?",
            (serial.strip(),),
        )
        return None if row is None else tool_from_row(row)

    def list(
        self, *, kind: ToolKind | None = None, include_retired: bool = False, limit: int = 100
    ) -> list[Tool]:
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        wanted = None if kind is None else kind.value
        rows = self._database.query(
            """
            SELECT id, serial, name, kind, calibrated_on, calibration_months, retired,
                   created_at, updated_at
              FROM tools
             WHERE (? IS NULL OR kind = ?)
               AND (? = 1 OR retired = 0)
             ORDER BY serial LIMIT ?
            """,
            (wanted, wanted, 1 if include_retired else 0, limit),
        )
        return [tool_from_row(row) for row in rows]

    def save(self, tool: Tool) -> Tool:
        try:
            self._database.execute(
                """
                UPDATE tools
                   SET name = ?, kind = ?, calibrated_on = ?, calibration_months = ?,
                       retired = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    tool.name,
                    tool.kind.value,
                    tool.calibrated_on,
                    tool.calibration_months,
                    int(tool.retired),
                    tool.updated_at,
                    tool.id,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(failure, entity="tool", detail=f"id {tool.id}") from failure
        return self.get(tool.id)


class ToolUseRepository:
    """Reads and writes the `work_order_tools` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, use: ToolUse) -> ToolUse:
        try:
            self._database.execute(
                "INSERT INTO work_order_tools (id, work_order_id, tool_id, used_on, recorded_at, "
                "recorded_by) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    use.id,
                    use.work_order_id,
                    use.tool_id,
                    use.used_on,
                    use.recorded_at,
                    use.recorded_by,
                ),
            )
        except StorageError as failure:
            error = as_domain_error(
                failure, entity="tool use", detail=f"work order {use.work_order_id}"
            )
            if isinstance(error, ConflictError):
                raise ConflictError(
                    "that instrument is already recorded for that job and day",
                    work_order_id=use.work_order_id,
                    used_on=use.used_on,
                ) from failure
            raise error from failure
        return use

    def list_for(self, work_order_id: str) -> list[ToolUse]:
        parse_id(work_order_id, "wo")
        rows = self._database.query(
            "SELECT id, work_order_id, tool_id, used_on, recorded_at, "
            "recorded_by FROM work_order_tools WHERE work_order_id = ? ORDER BY used_on, id",
            (work_order_id,),
        )
        return [tool_use_from_row(row) for row in rows]

    def list_for_with_serials(self, work_order_id: str) -> list[sqlite3.Row]:
        """Every use on a job, with the instrument's serial and whether it was in calibration."""
        parse_id(work_order_id, "wo")
        return self._database.query(
            """
            SELECT u.id, u.used_on, u.recorded_by, t.serial,
                   CASE WHEN t.calibrated_on IS NULL
                          OR t.retired = 1
                          OR julianday(u.used_on) > julianday(
                                 t.calibrated_on, '+' || t.calibration_months || ' months'
                             )
                        THEN 0 ELSE 1 END AS in_calibration
              FROM work_order_tools u
              JOIN tools t ON t.id = u.tool_id
             WHERE u.work_order_id = ?
             ORDER BY u.used_on, t.serial
            """,
            (work_order_id,),
        )

    def uncalibrated_uses(self, work_order_id: str) -> list[sqlite3.Row]:
        """Instruments used on a job whose calibration had lapsed on the day of use.

        The comparison happens in SQL against the stored calibration date and interval,
        so the answer is one statement rather than a loop over rows.
        """
        return self._database.query(
            """
            SELECT t.serial, u.used_on, t.calibrated_on, t.calibration_months
              FROM work_order_tools u
              JOIN tools t ON t.id = u.tool_id
             WHERE u.work_order_id = ?
               AND (
                    t.calibrated_on IS NULL
                    OR t.retired = 1
                    OR julianday(u.used_on) > julianday(
                        t.calibrated_on, '+' || t.calibration_months || ' months'
                    )
               )
             ORDER BY t.serial
            """,
            (work_order_id,),
        )
