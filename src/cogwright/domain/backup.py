"""Backup and restore rules: verify before you trust, never overwrite silently."""

from __future__ import annotations

from pathlib import Path

from cogwright.domain.base import Service
from cogwright.specs.clock import Clock
from cogwright.specs.errors import ConflictError, RuleViolationError
from cogwright.store.audit import AuditTrail
from cogwright.store.backup import BackupReport, copy_database, replace_with, verify_file
from cogwright.store.database import Database


class BackupService(Service):
    """Writes, verifies and restores database backups."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)

    def backup(self, target: Path, *, actor: str, overwrite: bool = False) -> BackupReport:
        """Write a verified copy of the database to `target`."""
        actor = self.require_actor(actor)
        if target.exists() and not overwrite:
            raise ConflictError("a file already exists at that path", path=str(target))
        if target.resolve() == self.database.path.resolve():
            raise RuleViolationError(
                "a backup cannot overwrite the database it is copying", path=str(target)
            )
        copy_database(self.database, target, overwrite=overwrite)
        report = verify_file(target)
        if not report.ok:
            raise RuleViolationError(
                "the backup failed verification",
                path=str(target),
                audit_ok=report.audit_ok,
                integrity_ok=report.integrity_ok,
            )
        self.record(
            actor=actor,
            action="database.backup",
            entity="database",
            entity_id="database",
            payload={
                "path": str(target),
                "bytes": report.byte_size,
                "schema_version": report.schema_version,
            },
        )
        return report

    def inspect(self, path: Path) -> BackupReport:
        """Check a file without writing anything."""
        return verify_file(path)

    def restore(self, source: Path, *, actor: str, overwrite: bool = False) -> BackupReport:
        """Replace the configured database with a verified backup."""
        actor = self.require_actor(actor)
        report = verify_file(source)
        if not report.ok:
            raise RuleViolationError(
                "refusing to restore a backup that fails verification",
                path=str(source),
                audit_ok=report.audit_ok,
                integrity_ok=report.integrity_ok,
            )
        current = self.database.path
        if current.exists() and not overwrite:
            raise ConflictError(
                "the database already exists; pass --force to replace it",
                path=str(current),
            )
        self.database.close()
        replace_with(source, current)
        restored = verify_file(current)
        self.database.open()
        self.record(
            actor=actor,
            action="database.restore",
            entity="database",
            entity_id="database",
            payload={"from": str(source), "bytes": restored.byte_size},
        )
        return restored
