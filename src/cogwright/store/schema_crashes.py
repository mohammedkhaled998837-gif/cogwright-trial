"""Crashes as rows, as an append-only migration.

The exit-2 path hands the operator a reference and writes the traceback to the log,
which is enough for the person watching the terminal and useless for the one who asks
tomorrow what happened last night. A crash is stored so it can be listed, with the
reference that was printed.
"""

from __future__ import annotations

CRASHES_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE crashes (
        id                  TEXT PRIMARY KEY,
        command             TEXT NOT NULL,
        message             TEXT NOT NULL,
        traceback           TEXT NOT NULL,
        actor               TEXT NOT NULL DEFAULT '',
        occurred_at         TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_crashes_when ON crashes (occurred_at)",
)
