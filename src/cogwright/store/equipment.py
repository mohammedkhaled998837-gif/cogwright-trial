"""Equipment persistence: the models a unit is built to."""

from __future__ import annotations

import sqlite3

from cogwright.specs.errors import NotFoundError, StorageError, ValidationError
from cogwright.specs.hours import Hours
from cogwright.specs.ids import parse_id
from cogwright.specs.records import MODEL_PREFIX, EquipmentModel
from cogwright.store.database import Database

# The unit repository moved to its own module; it is re-exported here because this is
# where the rest of the code has always found it.
from cogwright.store.equipment_units import (
    EquipmentUnitRepository as EquipmentUnitRepository,
)
from cogwright.store.equipment_units import unit_from_row as unit_from_row
from cogwright.store.integrity import as_domain_error

_MODEL_COLUMNS = (
    "id, manufacturer, model_code, rated_power_watts, rated_speed_rpm, "
    "bearing_bore_hundredths_mm, service_interval_hundredths_hours, created_at, updated_at"
)


def model_from_row(row: sqlite3.Row) -> EquipmentModel:
    return EquipmentModel(
        id=str(row["id"]),
        manufacturer=str(row["manufacturer"]),
        model_code=str(row["model_code"]),
        rated_power_watts=int(row["rated_power_watts"]),
        rated_speed_rpm=int(row["rated_speed_rpm"]),
        bearing_bore_hundredths_mm=int(row["bearing_bore_hundredths_mm"]),
        service_interval=Hours(int(row["service_interval_hundredths_hours"])),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class EquipmentModelRepository:
    """Reads and writes the `equipment_models` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, model: EquipmentModel) -> EquipmentModel:
        try:
            self._database.execute(
                "INSERT INTO equipment_models (id, manufacturer, model_code, rated_power_watts, "
                "rated_speed_rpm, bearing_bore_hundredths_mm, service_interval_hundredths_hours, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    model.id,
                    model.manufacturer,
                    model.model_code,
                    model.rated_power_watts,
                    model.rated_speed_rpm,
                    model.bearing_bore_hundredths_mm,
                    model.service_interval.hundredths,
                    model.created_at,
                    model.updated_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="equipment model", detail=f"code {model.model_code}"
            ) from failure
        return model

    def get(self, model_id: str) -> EquipmentModel:
        parse_id(model_id, MODEL_PREFIX)
        row = self._database.query_one(
            "SELECT id, manufacturer, model_code, rated_power_watts, rated_speed_rpm, "
            "bearing_bore_hundredths_mm, service_interval_hundredths_hours, created_at, "
            "updated_at FROM equipment_models WHERE id = ?",
            (model_id,),
        )
        if row is None:
            raise NotFoundError("no such equipment model", model_id=model_id)
        return model_from_row(row)

    def find_by_code(self, model_code: str) -> EquipmentModel | None:
        row = self._database.query_one(
            "SELECT id, manufacturer, model_code, rated_power_watts, rated_speed_rpm, "
            "bearing_bore_hundredths_mm, service_interval_hundredths_hours, created_at, "
            "updated_at FROM equipment_models WHERE model_code = ?",
            (model_code.strip().upper(),),
        )
        return None if row is None else model_from_row(row)

    def list(self, *, limit: int = 100) -> list[EquipmentModel]:
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        rows = self._database.query(
            "SELECT id, manufacturer, model_code, rated_power_watts, rated_speed_rpm, "
            "bearing_bore_hundredths_mm, service_interval_hundredths_hours, created_at, "
            "updated_at FROM equipment_models ORDER BY model_code LIMIT ?",
            (limit,),
        )
        return [model_from_row(row) for row in rows]

    def count(self) -> int:
        return int(self._database.scalar("SELECT count(*) FROM equipment_models") or 0)

    def save(self, model: EquipmentModel) -> EquipmentModel:
        try:
            self._database.execute(
                """
                UPDATE equipment_models
                   SET manufacturer = ?, model_code = ?, rated_power_watts = ?,
                       rated_speed_rpm = ?, bearing_bore_hundredths_mm = ?,
                       service_interval_hundredths_hours = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    model.manufacturer,
                    model.model_code,
                    model.rated_power_watts,
                    model.rated_speed_rpm,
                    model.bearing_bore_hundredths_mm,
                    model.service_interval.hundredths,
                    model.updated_at,
                    model.id,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="equipment model", detail=f"id {model.id}"
            ) from failure
        return self.get(model.id)
