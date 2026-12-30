"""Equipment units: the serialised machines, and the site each one stands on.

A model is a catalogue row; a unit is one machine with a serial number, an hour meter and a
warranty. They used to share a module because they are read together, but they are written by
different people - a model is set up once by whoever runs the catalogue, while units move
between sites for the rest of their lives - so they are two subjects.
"""

from __future__ import annotations

import sqlite3

from cogwright.specs.enums import UnitStatus
from cogwright.specs.errors import NotFoundError, StorageError, ValidationError
from cogwright.specs.hours import Hours
from cogwright.specs.ids import parse_id
from cogwright.specs.records import MODEL_PREFIX, UNIT_PREFIX, EquipmentUnit
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error

_UNIT_COLUMNS = (
    "id, model_id, site_id, serial_number, tag, status, commissioned_at, warranty_months, "
    "running_hundredths_hours, created_at, updated_at"
)


def unit_from_row(row: sqlite3.Row) -> EquipmentUnit:
    commissioned = row["commissioned_at"]
    return EquipmentUnit(
        id=str(row["id"]),
        model_id=str(row["model_id"]),
        site_id=str(row["site_id"]),
        serial_number=str(row["serial_number"]),
        tag=str(row["tag"]),
        status=UnitStatus(str(row["status"])),
        commissioned_at=None if commissioned is None else str(commissioned),
        warranty_months=int(row["warranty_months"]),
        running=Hours(int(row["running_hundredths_hours"])),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class EquipmentUnitRepository:
    """Reads and writes the `equipment_units` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, unit: EquipmentUnit) -> EquipmentUnit:
        try:
            self._database.execute(
                "INSERT INTO equipment_units (id, model_id, site_id, serial_number, tag, status, "
                "commissioned_at, warranty_months, running_hundredths_hours, created_at, "
                "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    unit.id,
                    unit.model_id,
                    unit.site_id,
                    unit.serial_number,
                    unit.tag,
                    unit.status.value,
                    unit.commissioned_at,
                    unit.warranty_months,
                    unit.running.hundredths,
                    unit.created_at,
                    unit.updated_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="equipment unit", detail=f"serial {unit.serial_number}"
            ) from failure
        return unit

    def get(self, unit_id: str) -> EquipmentUnit:
        parse_id(unit_id, UNIT_PREFIX)
        row = self._database.query_one(
            "SELECT id, model_id, site_id, serial_number, tag, status, commissioned_at, "
            "warranty_months, running_hundredths_hours, created_at, "
            "updated_at FROM equipment_units WHERE id = ?",
            (unit_id,),
        )
        if row is None:
            raise NotFoundError("no such equipment unit", unit_id=unit_id)
        return unit_from_row(row)

    def find_by_serial(self, serial_number: str) -> EquipmentUnit | None:
        row = self._database.query_one(
            "SELECT id, model_id, site_id, serial_number, tag, status, commissioned_at, "
            "warranty_months, running_hundredths_hours, created_at, "
            "updated_at FROM equipment_units WHERE serial_number = ?",
            (serial_number.strip(),),
        )
        return None if row is None else unit_from_row(row)

    def list_for_site(self, site_id: str, *, limit: int = 100) -> list[EquipmentUnit]:
        parse_id(site_id, "site")
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        rows = self._database.query(
            "SELECT id, model_id, site_id, serial_number, tag, status, commissioned_at, "
            "warranty_months, running_hundredths_hours, created_at, "
            "updated_at FROM equipment_units WHERE site_id = ? ORDER BY serial_number LIMIT ?",
            (site_id, limit),
        )
        return [unit_from_row(row) for row in rows]

    def list_for_model(self, model_id: str, *, limit: int = 100) -> list[EquipmentUnit]:
        parse_id(model_id, MODEL_PREFIX)
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        rows = self._database.query(
            "SELECT id, model_id, site_id, serial_number, tag, status, commissioned_at, "
            "warranty_months, running_hundredths_hours, created_at, "
            "updated_at FROM equipment_units WHERE model_id = ? ORDER BY serial_number LIMIT ?",
            (model_id, limit),
        )
        return [unit_from_row(row) for row in rows]

    def with_warranty(self, *, limit: int = 1000) -> list[dict[str, object]]:
        """Every unit with a warranty on record, and the day that warranty runs out.

        The end date is worked out in the query so a caller can filter and sort on it without
        reading every unit into Python first: a warranty is commissioned_at plus its months.
        """
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        rows = self._database.query(
            "SELECT u.serial_number, u.tag, u.status, s.code AS site_code, "
            "date(u.commissioned_at, printf('+%d months', u.warranty_months)) AS warranty_ends_on "
            "FROM equipment_units u JOIN sites s ON s.id = u.site_id "
            "WHERE u.warranty_months > 0 AND u.commissioned_at IS NOT NULL "
            "ORDER BY warranty_ends_on, u.serial_number LIMIT ?",
            (limit,),
        )
        return [dict(row) for row in rows]

    def all_units(self, *, limit: int = 1000) -> list[EquipmentUnit]:
        """Every unit on the books, by serial number."""
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        rows = self._database.query(
            "SELECT id, model_id, site_id, serial_number, tag, status, commissioned_at, "
            "warranty_months, running_hundredths_hours, created_at, "
            "updated_at FROM equipment_units ORDER BY serial_number LIMIT ?",
            (limit,),
        )
        return [unit_from_row(row) for row in rows]

    def listing(
        self, *, site_code: str | None = None, limit: int = 1000
    ) -> list[dict[str, object]]:
        """Every unit on the books with the site it stands at, for a register listing.

        The site is joined in rather than fetched per unit: a list of two hundred machines is two
        hundred extra queries the other way round.
        """
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        sql = (
            "SELECT u.serial_number, u.tag, u.status, "
            "u.running_hundredths_hours, s.code AS site_code "
            "FROM equipment_units u JOIN sites s ON s.id = u.site_id "
        )
        params: tuple[object, ...] = ()
        if site_code is not None:
            sql += "WHERE s.code = ? "
            params = (site_code,)
        sql += "ORDER BY s.code, u.serial_number LIMIT ?"
        rows = self._database.query(sql, (*params, limit))
        return [dict(row) for row in rows]

    def count(self) -> int:
        return int(self._database.scalar("SELECT count(*) FROM equipment_units") or 0)

    def save(self, unit: EquipmentUnit) -> EquipmentUnit:
        try:
            self._database.execute(
                """
                UPDATE equipment_units
                   SET tag = ?, status = ?, commissioned_at = ?, warranty_months = ?,
                       running_hundredths_hours = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    unit.tag,
                    unit.status.value,
                    unit.commissioned_at,
                    unit.warranty_months,
                    unit.running.hundredths,
                    unit.updated_at,
                    unit.id,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="equipment unit", detail=f"id {unit.id}"
            ) from failure
        return self.get(unit.id)
