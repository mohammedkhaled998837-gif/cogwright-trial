"""The stock count repository: the counts taken of the shelf, and the reason for each.

Kept apart from the parts repository because a count is a record of its own: it names what the
shelf said before, what was counted, and why the two disagreed, and it is never edited afterwards.
"""

from __future__ import annotations

import sqlite3

from cogwright.specs.errors import StorageError
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error


class StockCountRepository:
    """Reads and writes the `stock_counts` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(
        self,
        *,
        count_id: str,
        part_id: str,
        shelf_before: int,
        counted: int,
        reason: str,
        actor: str,
        counted_at: str,
    ) -> None:
        try:
            self._database.execute(
                "INSERT INTO stock_counts (id, part_id, shelf_before, counted, variance, reason, "
                "actor, counted_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    count_id,
                    part_id,
                    shelf_before,
                    counted,
                    counted - shelf_before,
                    reason,
                    actor,
                    counted_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="stock count", detail=f"part {part_id}"
            ) from failure

    def since(self, *, since: str) -> list[sqlite3.Row]:
        """Every count recorded from an instant onwards, oldest first."""
        return self._database.query(
            """
            SELECT sc.id, sc.shelf_before, sc.counted, sc.variance, sc.reason, sc.actor,
                   sc.counted_at, p.sku, p.name
              FROM stock_counts sc
              JOIN parts p ON p.id = sc.part_id
             WHERE sc.counted_at >= ?
             ORDER BY sc.counted_at, sc.id
            """,
            (since,),
        )
