"""Command counters as rows, as an append-only migration.

The counters lived in process memory, so the long-running `serve` process never saw a
command run by any other process: `/metrics` carried a registry that only knew about the
scrape itself. A shop that runs the CLI from a scheduler and scrapes it from a container
was watching an empty graph.
"""

from __future__ import annotations

COMMAND_METRICS_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE command_metrics (
        command         TEXT NOT NULL,
        status          TEXT NOT NULL,
        runs            INTEGER NOT NULL CHECK (runs >= 0),
        seconds_total   REAL NOT NULL CHECK (seconds_total >= 0),
        updated_at      TEXT NOT NULL,
        PRIMARY KEY (command, status)
    )
    """,
)
