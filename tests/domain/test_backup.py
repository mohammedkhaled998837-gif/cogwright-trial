"""Backups are verified, private, and never overwrite silently."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from cogwright.domain.backup import BackupService
from cogwright.domain.customers import CustomerService
from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import ConflictError, RuleViolationError, StorageError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def services(
    database: Database, clock: FixedClock, audit: AuditTrail
) -> tuple[CustomerService, BackupService]:
    return CustomerService(database, clock, audit), BackupService(database, clock, audit)


def test_a_backup_is_written_private_and_verified(
    services: tuple[CustomerService, BackupService], tmp_path: Path
) -> None:
    customers, backups = services
    customers.create(actor="ops", code="ACME", name="Acme Water")
    target = tmp_path / "backups" / "shop.db"
    report = backups.backup(target, actor="ops")
    assert target.exists()
    if os.name != "nt":  # Windows keeps access in lists, not in mode bits
        assert target.stat().st_mode & 0o777 == 0o600
    assert report.ok
    assert report.integrity_ok
    assert report.audit_ok
    assert report.schema_version == 23
    assert report.audit_entries == 1
    assert report.byte_size > 0


def test_a_backup_refuses_to_overwrite_without_permission(
    services: tuple[CustomerService, BackupService], tmp_path: Path
) -> None:
    _, backups = services
    target = tmp_path / "shop.db"
    target.write_text("something else")
    with pytest.raises(ConflictError, match="already exists"):
        backups.backup(target, actor="ops")
    report = backups.backup(target, actor="ops", overwrite=True)
    assert report.ok


def test_a_backup_cannot_overwrite_the_database_itself(
    services: tuple[CustomerService, BackupService], database: Database
) -> None:
    _, backups = services
    with pytest.raises(RuleViolationError, match="cannot overwrite the database"):
        backups.backup(database.path, actor="ops", overwrite=True)


def test_verifying_a_file_that_is_not_a_database_is_an_error(
    services: tuple[CustomerService, BackupService], tmp_path: Path
) -> None:
    _, backups = services
    junk = tmp_path / "notes.db"
    junk.write_text("this is not a database")
    with pytest.raises(StorageError, match="not a usable database"):
        backups.inspect(junk)
    with pytest.raises(StorageError, match="no such backup"):
        backups.inspect(tmp_path / "missing.db")


def test_a_restore_refuses_a_backup_that_fails_verification(
    services: tuple[CustomerService, BackupService], tmp_path: Path
) -> None:
    _, backups = services
    junk = tmp_path / "junk.db"
    junk.write_text("not a database at all")
    with pytest.raises(StorageError, match="not a usable database"):
        backups.restore(junk, actor="ops", overwrite=True)


def test_a_restore_needs_force_when_a_database_exists(
    services: tuple[CustomerService, BackupService], tmp_path: Path, database: Database
) -> None:
    _, backups = services
    good = tmp_path / "good.db"
    backups.backup(good, actor="ops")
    with pytest.raises(ConflictError, match="already exists"):
        backups.restore(good, actor="ops")


def test_a_restore_replaces_the_database_with_the_backup(
    services: tuple[CustomerService, BackupService], tmp_path: Path, database: Database
) -> None:
    customers, backups = services
    customers.create(actor="ops", code="ACME", name="Acme Water")
    good = tmp_path / "good.db"
    backups.backup(good, actor="ops")
    customers.create(actor="ops", code="LATER", name="Added after the backup")
    assert len(customers.list()) == 2
    report = backups.restore(good, actor="ops", overwrite=True)
    assert report.ok
    restored = {customer.code for customer in customers.list()}
    assert restored == {"ACME"}


def test_the_restore_report_is_serialisable(
    services: tuple[CustomerService, BackupService], tmp_path: Path
) -> None:
    _, backups = services
    report = backups.backup(tmp_path / "shop.db", actor="ops")
    payload = report.to_json()
    assert payload["ok"] is True
    assert str(payload["path"]).endswith("shop.db")
    assert isinstance(payload["byte_size"], int)


def test_a_restore_that_cannot_swap_leaves_the_database_untouched(
    services: tuple[CustomerService, BackupService],
    database: Database,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The swap is atomic: a failure to replace leaves the live database as it was.

    The old code wrote the backup over the database in place, so a write that failed
    halfway left a truncated database and no way back.
    """
    customers, backups = services
    customers.create(actor="ops", code="ACME", name="Acme Water")
    source = backups.backup(tmp_path / "copy.db", actor="ops").path

    def refuse(source_path: object, target_path: object) -> None:
        raise OSError("the disk went away")

    monkeypatch.setattr("pathlib.Path.replace", refuse)

    with pytest.raises(StorageError, match="could not restore"):
        backups.restore(source, actor="ops", overwrite=True)

    # The file's header bytes move when SQLite opens it, so the check is the data: the
    # customer is still there, and the database is not the truncated half-copy.
    import sqlite3

    rows = sqlite3.connect(database.path).execute("SELECT code FROM customers").fetchall()
    assert [row[0] for row in rows] == ["ACME"]
    leftovers = [p.name for p in database.path.parent.iterdir() if p.name.startswith(".")]
    assert leftovers == []
