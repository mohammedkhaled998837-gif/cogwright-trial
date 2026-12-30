"""Reading a spreadsheet into the shop, one entity per module.

Every importer follows the same contract: the header must be understood before a row is
read, every row lands or none does, and every refused row is reported with its line
number and the reason.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from cogwright.specs.errors import PartialResultError, ValidationError
from cogwright.store.database import Database

#: Columns an export writes and an import reads past, so a file can round-trip.
IGNORED_COLUMNS = ("id", "created_at", "updated_at")


@dataclass(frozen=True)
class ImportResult:
    """What an import did, and every row it refused."""

    imported: int
    failures: dict[int, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.failures

    def to_json(self) -> dict[str, object]:
        return {
            "imported": self.imported,
            "failures": {str(row): reason for row, reason in sorted(self.failures.items())},
            "ok": self.ok,
        }


def _run_batch(
    database: Database, rows: list[dict[str, str]], land: Callable[[int, dict[str, str]], None]
) -> ImportResult:
    """Try every row inside one transaction, reporting all the refusals at once."""
    imported = 0
    failures: dict[int, str] = {}
    with database.transaction():
        for position, row in enumerate(rows, start=1):
            database.execute(f"SAVEPOINT import_row_{position}")
            try:
                land(position, row)
            except Exception as refusal:
                database.execute(f"ROLLBACK TO import_row_{position}")
                database.execute(f"RELEASE import_row_{position}")
                failures[position] = _describe(refusal)
            else:
                database.execute(f"RELEASE import_row_{position}")
                imported += 1
        if failures:
            raise PartialResultError(
                f"{len(failures)} of {len(rows)} rows were refused, so nothing was imported",
                failures={str(row): reason for row, reason in sorted(failures.items())},
                imported=0,
            )
    return ImportResult(imported=imported)


def _thousandths(text: str) -> int:
    """A reading from a spreadsheet cell, refusing anything finer than a thousandth."""
    try:
        value = Decimal(text)
    except InvalidOperation as invalid:
        raise ValidationError("the reading must be a decimal number", value=text) from invalid
    if value < 0:
        raise ValidationError("a reading must not be negative", value=text)
    scaled = value * 1000
    if scaled != scaled.to_integral_value():
        raise ValidationError("a reading is finer than a thousandth", value=text)
    return int(scaled)


def _day(text: str) -> str:
    from cogwright.domain.tooling import as_day

    return as_day(text)


def _describe(refusal: Exception) -> str:
    message = getattr(refusal, "message", None)
    return str(message) if message is not None else str(refusal)
