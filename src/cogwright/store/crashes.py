"""Crash persistence: what went wrong, where, and with which reference."""

from __future__ import annotations

import sqlite3

from cogwright.specs.errors import ValidationError
from cogwright.store.database import Database


class CrashRepository:
    """Reads and writes the `crashes` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(
        self,
        *,
        crash_id: str,
        command: str,
        message: str,
        traceback: str,
        actor: str,
        occurred_at: str,
    ) -> None:
        self._database.execute(
            "INSERT INTO crashes (id, command, message, traceback, actor, occurred_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (crash_id, command, message, traceback, actor, occurred_at),
        )

    def since(self, *, since: str, limit: int = 100) -> list[sqlite3.Row]:
        """Crashes recorded from an instant onwards, newest first."""
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        return self._database.query(
            "SELECT id, command, message, traceback, actor, occurred_at FROM crashes "
            "WHERE occurred_at >= ? ORDER BY occurred_at DESC, id DESC LIMIT ?",
            (since, limit),
        )
