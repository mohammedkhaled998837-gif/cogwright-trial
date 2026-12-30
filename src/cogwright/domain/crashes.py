"""Reading the crash log: what failed, where, and under which reference.

The writer is the command line's last-resort handler; this is the reader an operator
uses the next morning, when the terminal that showed the traceback is long gone.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from cogwright.domain.base import Service
from cogwright.specs.clock import Clock, to_iso
from cogwright.store.audit import AuditTrail
from cogwright.store.crashes import CrashRepository
from cogwright.store.database import Database


@dataclass(frozen=True)
class Crash:
    """One recorded failure."""

    id: str
    command: str
    message: str
    traceback: str
    actor: str
    occurred_at: str


class CrashLog(Service):
    """The crash log, as a report reads it."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._crashes = CrashRepository(database)

    def recent(self, *, days: int = 30) -> list[Crash]:
        """Crashes from the last `days` days, newest first."""
        since = self.clock.now() - timedelta(days=days)
        return [
            Crash(
                id=str(row["id"]),
                command=str(row["command"]),
                message=str(row["message"]),
                traceback=str(row["traceback"]),
                actor=str(row["actor"]),
                occurred_at=str(row["occurred_at"]),
            )
            for row in self._crashes.since(since=to_iso(since))
        ]
