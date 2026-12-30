"""Stock counts as their own rows, as an append-only migration.

A count was only an audit line: enough to prove someone counted, not enough to ask what
the shelf has been losing over a quarter. Counts are business records, so they get a
table, and the audit line stays what it always was, the trail of who did it.
"""

from __future__ import annotations

STOCK_COUNTS_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE stock_counts (
        id                  TEXT PRIMARY KEY,
        part_id             TEXT NOT NULL REFERENCES parts (id) ON DELETE CASCADE,
        shelf_before        INTEGER NOT NULL CHECK (shelf_before >= 0),
        counted             INTEGER NOT NULL CHECK (counted >= 0),
        variance            INTEGER NOT NULL,
        reason              TEXT NOT NULL CHECK (length(trim(reason)) > 0),
        actor               TEXT NOT NULL CHECK (length(trim(actor)) > 0),
        counted_at          TEXT NOT NULL,
        CHECK (variance = counted - shelf_before)
    )
    """,
    "CREATE INDEX idx_stock_counts_part ON stock_counts (part_id, counted_at)",
    "CREATE INDEX idx_stock_counts_when ON stock_counts (counted_at)",
)
