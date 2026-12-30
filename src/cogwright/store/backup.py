"""Backups: SQLite's own copy API, and a check that the copy is worth keeping.

A file copied with `cp` while a writer holds the database can be torn. `Database.backup`
uses SQLite's online backup, which takes a consistent snapshot even with a writer
present. The copy is then opened read-only and checked: page integrity, schema
version, and the audit chain. A backup nobody verified is a hope, not a backup.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from cogwright.specs.errors import StorageError
from cogwright.store.database import Database

BACKUP_MODE = 0o600


@dataclass(frozen=True)
class BackupReport:
    """What a backup or restore wrote, and what the verification found."""

    path: Path
    byte_size: int
    schema_version: int
    audit_entries: int
    audit_ok: bool
    integrity_ok: bool

    @property
    def ok(self) -> bool:
        return self.audit_ok and self.integrity_ok

    def to_json(self) -> dict[str, object]:
        return {
            "path": str(self.path),
            "byte_size": self.byte_size,
            "schema_version": self.schema_version,
            "audit_entries": self.audit_entries,
            "audit_ok": self.audit_ok,
            "integrity_ok": self.integrity_ok,
            "ok": self.ok,
        }


def copy_database(database: Database, target: Path, *, overwrite: bool = False) -> Path:
    """Write a consistent copy of `database` to `target`, created private.

    An existing file is removed first when overwriting: SQLite refuses to write its
    backup into a file that is not already a database, which is exactly the case a
    caller who passed ``--force`` is asking to replace.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    if overwrite and target.exists():
        target.unlink()
    destination = sqlite3.connect(str(target))
    try:
        database.connection.backup(destination)
    except sqlite3.Error as failure:
        raise StorageError(
            "could not write the backup", path=str(target), reason=str(failure)
        ) from failure
    finally:
        destination.close()
    target.chmod(BACKUP_MODE)
    return target


def verify_file(path: Path) -> BackupReport:
    """Open a database read-only and check that it is intact and self-consistent."""
    if not path.exists():
        raise StorageError("no such backup file", path=str(path))
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as failure:
        raise StorageError(
            "could not open the backup", path=str(path), reason=str(failure)
        ) from failure
    connection.row_factory = sqlite3.Row
    try:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        integrity_ok = integrity is not None and str(integrity[0]) == "ok"
        version_row = connection.execute(
            "SELECT coalesce(max(version), 0) AS version FROM schema_migrations"
        ).fetchone()
        entries_row = connection.execute("SELECT count(*) AS total FROM audit_log").fetchone()
        audit_ok = _audit_chain_is_intact(connection)
    except sqlite3.Error as failure:
        raise StorageError(
            "the backup is not a usable database", path=str(path), reason=str(failure)
        ) from failure
    finally:
        connection.close()
    return BackupReport(
        path=path,
        byte_size=path.stat().st_size,
        schema_version=0 if version_row is None else int(version_row["version"]),
        audit_entries=0 if entries_row is None else int(entries_row["total"]),
        audit_ok=audit_ok,
        integrity_ok=integrity_ok,
    )


def _audit_chain_is_intact(connection: sqlite3.Connection) -> bool:
    """Recompute the audit chain of a file without trusting the running application."""
    from cogwright.store.audit import GENESIS_HASH, entry_digest

    previous = GENESIS_HASH
    for row in connection.execute("SELECT * FROM audit_log ORDER BY id"):
        expected = entry_digest(
            at=str(row["at"]),
            actor=str(row["actor"]),
            action=str(row["action"]),
            entity=str(row["entity"]),
            entity_id=str(row["entity_id"]),
            payload_text=str(row["payload"]),
            previous_hash=previous,
        )
        if str(row["previous_hash"]) != previous or str(row["entry_hash"]) != expected:
            return False
        previous = expected
    return True


def replace_with(source: Path, target: Path) -> Path:
    """Copy a verified backup over the configured database, keeping it private."""
    target.parent.mkdir(parents=True, exist_ok=True)
    # Written beside the database and swapped in with one rename: a copy that fails
    # halfway leaves the live database exactly as it was, and a rename either happened or
    # it did not. Writing over the file in place destroyed the database a restore failed on.
    temporary = target.with_name(f".{target.name}.restoring")
    try:
        with temporary.open("wb") as handle:
            handle.write(source.read_bytes())
            handle.flush()
            os.fsync(handle.fileno())
        temporary.chmod(BACKUP_MODE)
        temporary.replace(target)
    except OSError as failure:
        temporary.unlink(missing_ok=True)
        raise StorageError(
            "could not restore the backup", path=str(target), reason=str(failure)
        ) from failure
    for suffix in ("-wal", "-shm"):
        stale = target.with_name(target.name + suffix)
        if stale.exists():
            stale.unlink()
    return target
