"""The handle keeps the file private and the transaction boundaries honest."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest

from cogwright.specs.errors import StorageError
from cogwright.store.database import Database, DatabaseConfig


def test_database_file_is_created_private(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "cogwright.db"
    with Database(DatabaseConfig(path=path)):
        pass
    assert path.exists()
    if os.name != "nt":  # Windows keeps access in lists, not in mode bits
        assert path.stat().st_mode & 0o777 == 0o600


def test_foreign_keys_are_enforced(database: Database) -> None:
    with pytest.raises(StorageError, match="statement failed"):
        database.execute(
            "INSERT INTO sites (id, customer_id, code, name, country, created_at, updated_at)"
            " VALUES ('s1', 'missing', 'MAIN', 'Main plant', 'US', 'now', 'now')"
        )


def test_transaction_commits(database: Database) -> None:
    with database.transaction():
        database.execute(
            "INSERT INTO customers (id, code, name, currency, terms, created_at, updated_at)"
            " VALUES ('c1', 'ACME', 'Acme', 'USD', 'net_30', 'now', 'now')"
        )
    assert database.scalar("SELECT count(*) FROM customers") == 1


def test_transaction_rolls_back_on_error(database: Database) -> None:
    with pytest.raises(RuntimeError), database.transaction():
        database.execute(
            "INSERT INTO customers (id, code, name, currency, terms, created_at, updated_at)"
            " VALUES ('c1', 'ACME', 'Acme', 'USD', 'net_30', 'now', 'now')"
        )
        raise RuntimeError("rule refused the write")
    assert database.scalar("SELECT count(*) FROM customers") == 0


def test_nested_transaction_joins_the_outer_one(database: Database) -> None:
    with pytest.raises(RuntimeError), database.transaction():
        with database.transaction():
            database.execute(
                "INSERT INTO customers (id, code, name, currency, terms, created_at, updated_at)"
                " VALUES ('c1', 'ACME', 'Acme', 'USD', 'net_30', 'now', 'now')"
            )
        assert database.in_transaction
        raise RuntimeError("the outer transaction fails")
    assert database.scalar("SELECT count(*) FROM customers") == 0


def test_transaction_depth_resets_after_use(database: Database) -> None:
    observed: list[bool] = []
    with database.transaction():
        observed.append(database.in_transaction)
    observed.append(database.in_transaction)
    assert observed == [True, False]


def test_closed_database_refuses_statements(tmp_path: Path) -> None:
    database = Database(DatabaseConfig(path=tmp_path / "cogwright.db"))
    database.open().close()
    with pytest.raises(StorageError, match="not open"):
        database.query("SELECT 1")


def test_query_one_and_scalar_handle_empty_results(database: Database) -> None:
    assert database.query_one("SELECT 1 WHERE 0") is None
    assert database.scalar("SELECT 1 WHERE 0") is None
    assert database.scalar("SELECT 41 + 1") == 42


def test_negative_busy_timeout_is_refused(tmp_path: Path) -> None:
    with pytest.raises(StorageError, match="busy timeout"):
        DatabaseConfig(path=tmp_path / "x.db", busy_timeout_ms=-1)


def test_unwritable_parent_is_reported_as_a_storage_error(tmp_path: Path) -> None:
    blocked = tmp_path / "blocked"
    blocked.write_text("not a directory")
    with pytest.raises(StorageError, match="could not open"):
        Database(DatabaseConfig(path=blocked / "cogwright.db")).open()


def test_rows_are_mapping_like(database: Database) -> None:
    row = database.query_one("SELECT 'value' AS key")
    assert row is not None
    assert row["key"] == "value"
    assert isinstance(row, sqlite3.Row)


def test_a_bad_statement_is_reported_as_a_storage_error(database: Database) -> None:
    with pytest.raises(StorageError, match="statement failed"):
        database.execute("INSERT INTO nope (id) VALUES (1)")
    with pytest.raises(StorageError, match="statement failed"):
        database.execute_returning_id("INSERT INTO nope (id) VALUES (1)")
    with pytest.raises(StorageError, match="query failed"):
        database.query("SELECT * FROM nope")


def test_insert_returns_the_new_row_id(database: Database) -> None:
    row_id = database.execute_returning_id(
        "INSERT INTO customers (id, code, name, currency, terms, created_at, updated_at)"
        " VALUES ('c1', 'ACME', 'Acme', 'USD', 'net_30', 'now', 'now')"
    )
    assert row_id == 1


def test_reopening_an_existing_file_keeps_its_contents(tmp_path: Path) -> None:
    path = tmp_path / "cogwright.db"
    with Database(DatabaseConfig(path=path)) as first:
        first.execute("CREATE TABLE probe (id INTEGER PRIMARY KEY, note TEXT)")
        first.execute("INSERT INTO probe (note) VALUES ('kept')")
    with Database(DatabaseConfig(path=path)) as second:
        assert second.scalar("SELECT note FROM probe") == "kept"
        if os.name != "nt":  # Windows keeps access in lists, not in mode bits
            assert path.stat().st_mode & 0o777 == 0o600
