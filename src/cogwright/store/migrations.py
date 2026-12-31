"""Migrations: append-only, contiguity-checked, applied one transaction at a time.

A migration list that is only ever appended to is what makes an old database
upgradable. `apply()` refuses to run when the list has a gap or a duplicate
version, because either one means the code and the database disagree about
history, and guessing is how a schema silently loses a table.
"""

from __future__ import annotations

from dataclasses import dataclass

from cogwright.specs.clock import Clock, to_iso
from cogwright.specs.errors import StorageError
from cogwright.store.database import Database
from cogwright.store.legacy_postings import restore_history
from cogwright.store.schema import (
    CALIBRATION_SCHEMA,
    CONDITION_SCHEMA,
    INITIAL_SCHEMA,
    INVOICE_SEQUENCE,
    READING_WORK_ORDER_SCHEMA,
    WORK_ORDERS_SCHEMA,
)
from cogwright.store.schema_balances import BALANCES_SCHEMA_V1
from cogwright.store.schema_billing import CATALOGUE_AND_BILLING_SCHEMA
from cogwright.store.schema_collections import COLLECTIONS_SCHEMA
from cogwright.store.schema_crashes import CRASHES_SCHEMA
from cogwright.store.schema_credit import CREDIT_LIMIT_SCHEMA
from cogwright.store.schema_credit_notes import CREDIT_NOTES_SCHEMA
from cogwright.store.schema_credit_tax import CREDIT_TAX_SCHEMA
from cogwright.store.schema_metrics import COMMAND_METRICS_SCHEMA
from cogwright.store.schema_payments import INVOICE_PAYMENTS_SCHEMA
from cogwright.store.schema_postings import POSTINGS_SCHEMA
from cogwright.store.schema_purchasing import PURCHASING_SCHEMA
from cogwright.store.schema_rates import LABOUR_RATE_CURRENCY_SCHEMA
from cogwright.store.schema_recoveries import INVOICE_RECOVERIES_SCHEMA
from cogwright.store.schema_refunds import INVOICE_REFUNDS_SCHEMA
from cogwright.store.schema_stock_counts import STOCK_COUNTS_SCHEMA
from cogwright.store.schema_write_off import WRITE_OFF_SCHEMA
from cogwright.store.schema_write_offs import INVOICE_WRITE_OFFS_SCHEMA


@dataclass(frozen=True)
class Migration:
    """One numbered, named, irreversible step in the schema's history."""

    version: int
    name: str
    statements: tuple[str, ...]


MIGRATIONS: tuple[Migration, ...] = (
    Migration(version=1, name="initial_schema", statements=INITIAL_SCHEMA),
    Migration(version=2, name="work_orders", statements=WORK_ORDERS_SCHEMA),
    Migration(
        version=3,
        name="catalogue_and_billing",
        statements=CATALOGUE_AND_BILLING_SCHEMA,
    ),
    Migration(version=4, name="invoice_sequence", statements=INVOICE_SEQUENCE),
    Migration(version=5, name="calibration", statements=CALIBRATION_SCHEMA),
    Migration(version=6, name="condition_monitoring", statements=CONDITION_SCHEMA),
    Migration(version=7, name="reading_work_order", statements=READING_WORK_ORDER_SCHEMA),
    Migration(version=8, name="collections", statements=COLLECTIONS_SCHEMA),
    Migration(version=9, name="credit_limit", statements=CREDIT_LIMIT_SCHEMA),
    Migration(version=10, name="invoice_payments", statements=INVOICE_PAYMENTS_SCHEMA),
    Migration(version=11, name="credit_notes", statements=CREDIT_NOTES_SCHEMA),
    Migration(version=12, name="invoice_refunds", statements=INVOICE_REFUNDS_SCHEMA),
    Migration(version=13, name="stock_counts", statements=STOCK_COUNTS_SCHEMA),
    Migration(version=14, name="purchasing", statements=PURCHASING_SCHEMA),
    Migration(version=15, name="crashes", statements=CRASHES_SCHEMA),
    Migration(version=16, name="invoice_balances", statements=BALANCES_SCHEMA_V1),
    Migration(version=17, name="credit_note_tax", statements=CREDIT_TAX_SCHEMA),
    Migration(version=18, name="command_metrics", statements=COMMAND_METRICS_SCHEMA),
    Migration(version=19, name="labour_rate_currency", statements=LABOUR_RATE_CURRENCY_SCHEMA),
    Migration(version=20, name="invoice_write_off", statements=WRITE_OFF_SCHEMA),
    Migration(version=21, name="invoice_write_offs", statements=INVOICE_WRITE_OFFS_SCHEMA),
    Migration(version=22, name="invoice_recoveries", statements=INVOICE_RECOVERIES_SCHEMA),
    Migration(version=23, name="dated_postings", statements=POSTINGS_SCHEMA),
)


def validate_contiguity(migrations: tuple[Migration, ...]) -> None:
    """Refuse a migration list that skips, repeats or misnumbers a version."""
    expected = 1
    for migration in migrations:
        if migration.version != expected:
            raise StorageError(
                "migration versions must start at 1 and be contiguous",
                expected=expected,
                found=migration.version,
                name=migration.name,
            )
        expected += 1


def current_version(database: Database) -> int:
    """The highest migration version already applied, or 0 for an empty database."""
    exists = database.scalar(
        "SELECT count(*) FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
    )
    if not exists:
        return 0
    version = database.scalar("SELECT coalesce(max(version), 0) FROM schema_migrations")
    return int(version or 0)


def refuse_a_newer_schema(database: Database) -> None:
    """Refuse a database written by a build that knows more than this one.

    `apply` only moves a database forward, so a file left behind by a newer
    release is silently *older* than the code reading it: the extra columns and
    tables are simply not mentioned by this build, and a write here drops
    whatever the newer build was keeping in them. There is no upgrade path back
    down, so the only safe answer is to stop before the first write.
    """
    known = MIGRATIONS[-1].version if MIGRATIONS else 0
    found = current_version(database)
    if found > known:
        raise StorageError(
            "the database was written by a newer cogwright and cannot be opened by this one",
            database_version=found,
            known_version=known,
        )


def apply(database: Database, clock: Clock) -> list[int]:
    """Apply every pending migration in order; return the versions applied."""
    validate_contiguity(MIGRATIONS)
    refuse_a_newer_schema(database)
    applied: list[int] = []
    for migration in MIGRATIONS:
        if migration.version <= current_version(database):
            continue
        with database.transaction():
            database.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version     INTEGER PRIMARY KEY,
                    name        TEXT NOT NULL,
                    applied_at  TEXT NOT NULL
                )
                """
            )
            for statement in migration.statements:
                database.execute(statement)
            if migration.version == 23:
                restore_history(database)
            database.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (migration.version, migration.name, to_iso(clock.now())),
            )
        applied.append(migration.version)
    return applied


def applied_migrations(database: Database) -> list[tuple[int, str, str]]:
    """Every applied migration, oldest first, as (version, name, applied_at)."""
    if current_version(database) == 0:
        return []
    rows = database.query(
        "SELECT version, name, applied_at FROM schema_migrations ORDER BY version"
    )
    return [(int(row["version"]), str(row["name"]), str(row["applied_at"])) for row in rows]
