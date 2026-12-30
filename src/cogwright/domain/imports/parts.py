"""Reading a spreadsheet into the shop, one entity per module.

Every importer follows the same contract: the header must be understood before a row is
read, every row lands or none does, and every refused row is reported with its line
number and the reason.
"""

from __future__ import annotations

from cogwright.domain.base import Service
from cogwright.domain.imports.batch import ImportResult, _run_batch
from cogwright.specs.clock import Clock
from cogwright.specs.enums import PartClass, parse_enum
from cogwright.specs.errors import ValidationError
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.catalogue import PART_PREFIX, Part
from cogwright.store.audit import AuditTrail
from cogwright.store.catalogue import PartRepository
from cogwright.store.database import Database

REQUIRED_COLUMNS = ("sku", "name", "part_class", "unit_cost", "unit_price")
OPTIONAL_COLUMNS = ("stock_on_hand", "reorder_point")
KNOWN_COLUMNS = REQUIRED_COLUMNS + OPTIONAL_COLUMNS


class PartImportService(Service):
    """Imports a parts price list from already-parsed rows."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._parts = PartRepository(database)

    def check_columns(self, columns: list[str]) -> None:
        """Refuse a file whose header cannot be understood, before reading a row."""
        normalised = [column.strip().lower() for column in columns]
        unknown = sorted(set(normalised) - set(KNOWN_COLUMNS))
        if unknown:
            raise ValidationError(
                "the file has columns Cogwright does not recognise",
                unknown=unknown,
                known=list(KNOWN_COLUMNS),
            )
        missing = [column for column in REQUIRED_COLUMNS if column not in normalised]
        if missing:
            raise ValidationError("the file is missing required columns", missing=missing)

    def import_parts(
        self, *, actor: str, rows: list[dict[str, str]], currency: str
    ) -> ImportResult:
        """Import every row, or none of them."""
        actor = self.require_actor(actor)
        if not rows:
            return ImportResult(imported=0)
        self.check_columns(list(rows[0]))

        def land(position: int, row: dict[str, str]) -> None:
            part = self._build(row, currency)
            self._parts.add(part)
            self.record(
                actor=actor,
                action="part.import",
                entity="part",
                entity_id=part.id,
                payload={"sku": part.sku, "row": position},
            )

        return _run_batch(self.database, rows, land)

    def _build(self, row: dict[str, str], currency: str) -> Part:
        stamp = self.stamp()
        cleaned = {key.strip().lower(): (value or "").strip() for key, value in row.items()}
        stock = cleaned.get("stock_on_hand", "")
        reorder = cleaned.get("reorder_point", "")
        return Part(
            id=new_id(PART_PREFIX),
            sku=cleaned["sku"],
            name=cleaned["name"],
            part_class=parse_enum(PartClass, cleaned["part_class"], field="part_class"),
            unit_cost=Money.parse(cleaned["unit_cost"], currency),
            unit_price=Money.parse(cleaned["unit_price"], currency),
            stock_on_hand=int(stock) if stock else 0,
            reorder_point=int(reorder) if reorder else 0,
            created_at=stamp,
            updated_at=stamp,
        )
