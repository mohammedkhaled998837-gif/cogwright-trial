"""The labour rate card: what an hour of each class of work is charged at.

Kept apart from the parts because it is the other half of a quote and it changes for a different
reason: a part price follows a supplier, a rate follows what the shop pays its technicians.
"""

from __future__ import annotations

import sqlite3

from cogwright.specs.enums import RateClass
from cogwright.specs.errors import NotFoundError, StorageError
from cogwright.specs.money import Money
from cogwright.specs.records.catalogue import LabourRate
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error

_RATE_COLUMNS = "rate_class, currency, hourly_rate_minor, updated_at"


def rate_from_row(row: sqlite3.Row) -> LabourRate:
    return LabourRate(
        rate_class=RateClass(str(row["rate_class"])),
        hourly_rate=Money(int(row["hourly_rate_minor"]), str(row["currency"])),
        updated_at=str(row["updated_at"]),
    )


class LabourRateRepository:
    """Reads and writes the `labour_rates` rate card."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def set(self, rate: LabourRate) -> LabourRate:
        try:
            self._database.execute(
                """
                INSERT INTO labour_rates (rate_class, currency, hourly_rate_minor, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (rate_class, currency) DO UPDATE SET
                    hourly_rate_minor = excluded.hourly_rate_minor,
                    updated_at = excluded.updated_at
                """,
                (rate.rate_class.value, rate.currency, rate.hourly_rate.minor, rate.updated_at),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="labour rate", detail=rate.rate_class.value
            ) from failure
        return rate

    def get(self, rate_class: RateClass, currency: str) -> LabourRate:
        """The rate for one class in one currency; a rate in another currency is not it."""
        row = self._database.query_one(
            "SELECT rate_class, currency, hourly_rate_minor, "
            "updated_at FROM labour_rates WHERE rate_class = ? AND currency = ?",
            (rate_class.value, currency),
        )
        if row is None:
            raise NotFoundError(
                "no hourly rate is set for that class in that currency",
                rate_class=rate_class.value,
                currency=currency,
            )
        return rate_from_row(row)

    def list(self, currency: str | None = None) -> list[LabourRate]:
        if currency is None:
            rows = self._database.query(
                "SELECT rate_class, currency, hourly_rate_minor, "
                "updated_at FROM labour_rates ORDER BY currency, rate_class"
            )
        else:
            rows = self._database.query(
                "SELECT rate_class, currency, hourly_rate_minor, "
                "updated_at FROM labour_rates WHERE currency = ? ORDER BY rate_class",
                (currency,),
            )
        return [rate_from_row(row) for row in rows]


__all__ = ["LabourRateRepository", "rate_from_row"]
