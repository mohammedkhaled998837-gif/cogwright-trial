"""Migrations are append-only, contiguous and idempotent."""

from __future__ import annotations

import pytest

from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import StorageError
from cogwright.store.database import Database
from cogwright.store.migrations import (
    MIGRATIONS,
    Migration,
    applied_migrations,
    apply,
    current_version,
    refuse_a_newer_schema,
    validate_contiguity,
)


def test_a_fresh_database_is_at_version_zero(empty_database: Database) -> None:
    assert current_version(empty_database) == 0
    assert applied_migrations(empty_database) == []


def test_apply_reports_the_versions_it_applied(empty_database: Database, clock: FixedClock) -> None:
    expected = list(range(1, 24))
    assert apply(empty_database, clock) == expected
    assert current_version(empty_database) == 23


def test_applying_twice_changes_nothing(empty_database: Database, clock: FixedClock) -> None:
    apply(empty_database, clock)
    assert apply(empty_database, clock) == []
    assert len(applied_migrations(empty_database)) == 23


def test_applied_migration_records_its_name_and_time(
    empty_database: Database, clock: FixedClock
) -> None:
    apply(empty_database, clock)
    assert applied_migrations(empty_database) == [
        (1, "initial_schema", "2026-03-04T05:06:07.890Z"),
        (2, "work_orders", "2026-03-04T05:06:07.890Z"),
        (3, "catalogue_and_billing", "2026-03-04T05:06:07.890Z"),
        (4, "invoice_sequence", "2026-03-04T05:06:07.890Z"),
        (5, "calibration", "2026-03-04T05:06:07.890Z"),
        (6, "condition_monitoring", "2026-03-04T05:06:07.890Z"),
        (7, "reading_work_order", "2026-03-04T05:06:07.890Z"),
        (8, "collections", "2026-03-04T05:06:07.890Z"),
        (9, "credit_limit", "2026-03-04T05:06:07.890Z"),
        (10, "invoice_payments", "2026-03-04T05:06:07.890Z"),
        (11, "credit_notes", "2026-03-04T05:06:07.890Z"),
        (12, "invoice_refunds", "2026-03-04T05:06:07.890Z"),
        (13, "stock_counts", "2026-03-04T05:06:07.890Z"),
        (14, "purchasing", "2026-03-04T05:06:07.890Z"),
        (15, "crashes", "2026-03-04T05:06:07.890Z"),
        (16, "invoice_balances", "2026-03-04T05:06:07.890Z"),
        (17, "credit_note_tax", "2026-03-04T05:06:07.890Z"),
        (18, "command_metrics", "2026-03-04T05:06:07.890Z"),
        (19, "labour_rate_currency", "2026-03-04T05:06:07.890Z"),
        (20, "invoice_write_off", "2026-03-04T05:06:07.890Z"),
        (21, "invoice_write_offs", "2026-03-04T05:06:07.890Z"),
        (22, "invoice_recoveries", "2026-03-04T05:06:07.890Z"),
        (23, "dated_postings", "2026-03-04T05:06:07.890Z"),
    ]


def test_contiguity_rejects_a_gap() -> None:
    with pytest.raises(StorageError, match="contiguous"):
        validate_contiguity((Migration(1, "one", ()), Migration(3, "three", ())))


def test_contiguity_rejects_a_repeat() -> None:
    with pytest.raises(StorageError, match="contiguous"):
        validate_contiguity((Migration(1, "one", ()), Migration(1, "one again", ())))


def test_the_shipped_list_is_contiguous() -> None:
    validate_contiguity(MIGRATIONS)
    assert MIGRATIONS[0].version == 1


def test_migration_statements_are_all_ddl() -> None:
    for migration in MIGRATIONS:
        assert migration.statements
        for statement in migration.statements:
            assert (
                statement.strip()
                .upper()
                .startswith(("CREATE", "ALTER", "INSERT", "UPDATE", "DROP"))
            )


def test_no_migration_drops_a_table_it_does_not_rebuild() -> None:
    """A table may be rebuilt in place - copied, dropped, renamed - but never just lost."""
    for migration in MIGRATIONS:
        created = {
            statement.split()[2].lower()
            for statement in migration.statements
            if statement.strip().upper().startswith("CREATE TABLE")
        }
        renamed = {
            statement.split()[5].lower()
            for statement in migration.statements
            if statement.strip().upper().startswith("ALTER TABLE")
            and statement.strip().upper().endswith("RENAME TO LABOUR_RATES")
        }
        for statement in migration.statements:
            if not statement.strip().upper().startswith("DROP TABLE"):
                continue
            dropped = statement.split()[2].lower()
            assert dropped in created or renamed, f"migration {migration.version} drops {dropped}"


def _written_by_a_newer_build(database: Database, clock: FixedClock, version: int) -> None:
    """Leave behind the one row a newer release would have written."""
    database.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version     INTEGER PRIMARY KEY,
            name        TEXT NOT NULL,
            applied_at  TEXT NOT NULL
        )
        """
    )
    database.execute(
        "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
        (version, "from_the_future", "2027-01-01T00:00:00+00:00"),
    )


def test_a_database_from_a_newer_build_is_refused(
    empty_database: Database, clock: FixedClock
) -> None:
    """A newer schema is not something an older build can write to safely."""
    _written_by_a_newer_build(empty_database, clock, MIGRATIONS[-1].version + 1)

    with pytest.raises(StorageError) as raised:
        refuse_a_newer_schema(empty_database)

    assert raised.value.context["database_version"] == MIGRATIONS[-1].version + 1
    assert raised.value.context["known_version"] == MIGRATIONS[-1].version


def test_apply_stops_before_it_touches_a_newer_database(
    empty_database: Database, clock: FixedClock
) -> None:
    """The check runs first, so no pending migration is applied to a newer file."""
    _written_by_a_newer_build(empty_database, clock, MIGRATIONS[-1].version + 1)
    before = empty_database.scalar("SELECT count(*) FROM schema_migrations")

    with pytest.raises(StorageError):
        apply(empty_database, clock)

    assert empty_database.scalar("SELECT count(*) FROM schema_migrations") == before


def test_a_database_at_the_shipped_version_is_accepted(
    empty_database: Database, clock: FixedClock
) -> None:
    """The ordinary case: a file this build has just migrated is not refused."""
    apply(empty_database, clock)

    refuse_a_newer_schema(empty_database)

    assert current_version(empty_database) == MIGRATIONS[-1].version
