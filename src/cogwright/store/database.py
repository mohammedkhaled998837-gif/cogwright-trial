"""The database handle: one connection, explicit transactions, private files.

Cogwright runs against a single SQLite file. Two properties matter more than
speed here:

* **One transaction boundary per multi-row write.** `transaction()` opens with
  ``BEGIN IMMEDIATE`` so a check-then-write rule cannot be beaten by a second
  process between the check and the write. A nested call joins the outer
  transaction instead of opening a second one, so a domain rule can call a
  repository that calls another repository and still commit once.
* **The file is private.** The database and anything written beside it are
  created ``0600``: they hold customer names, prices and invoices.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cogwright.specs.clock import day_of, from_iso
from cogwright.specs.errors import StorageError

SCHEMA_VERSION_PRAGMA = "user_version"


@dataclass(frozen=True)
class DatabaseConfig:
    """Where the database lives and how patient the writer should be."""

    path: Path
    busy_timeout_ms: int = 5000

    def __post_init__(self) -> None:
        if self.busy_timeout_ms < 0:
            raise StorageError("busy timeout must not be negative")


class Database:
    """A SQLite connection with Cogwright's pragmas and transaction rules."""

    def __init__(self, config: DatabaseConfig) -> None:
        self._config = config
        self._connection: sqlite3.Connection | None = None
        self._depth = 0

    # -- lifecycle --------------------------------------------------------
    @property
    def path(self) -> Path:
        return self._config.path

    @property
    def connection(self) -> sqlite3.Connection:
        if self._connection is None:
            raise StorageError("database is not open", path=str(self._config.path))
        return self._connection

    def open(self) -> Database:
        """Open the file, creating it 0600 when it does not exist."""
        if self._connection is not None:
            return self
        path = self._config.path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            existed = path.exists()
            connection = sqlite3.connect(str(path), isolation_level=None)
            if not existed:
                path.chmod(0o600)
        except OSError as failure:
            raise StorageError(
                "could not open the database file",
                path=str(path),
                reason=str(failure),
            ) from failure
        connection.row_factory = sqlite3.Row
        # A released job still needs a bill. Collecting the debt is separate from open work.
        connection.create_function(
            "open_work",
            1,
            lambda state: state is not None and state not in ("invoiced", "closed", "cancelled"),
            deterministic=True,
        )
        connection.create_function(
            "shop_day",
            2,
            lambda stamp, tz: day_of(from_iso(stamp), tz).isoformat() if stamp else None,
            deterministic=True,
        )
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = FULL")
        connection.execute(f"PRAGMA busy_timeout = {int(self._config.busy_timeout_ms)}")
        self._connection = connection
        return self

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
            self._depth = 0

    def __enter__(self) -> Database:
        return self.open()

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # -- transactions -----------------------------------------------------
    @property
    def in_transaction(self) -> bool:
        return self._depth > 0

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Open a write transaction, or join the one already open."""
        connection = self.connection
        if self._depth > 0:
            self._depth += 1
            try:
                yield connection
            finally:
                self._depth -= 1
            return
        try:
            connection.execute("BEGIN IMMEDIATE")
        except sqlite3.Error as failure:
            raise StorageError("could not start a transaction", reason=str(failure)) from failure
        self._depth = 1
        try:
            yield connection
        except BaseException:
            connection.execute("ROLLBACK")
            raise
        else:
            try:
                connection.execute("COMMIT")
            except sqlite3.Error as failure:
                connection.execute("ROLLBACK")
                raise StorageError("could not commit", reason=str(failure)) from failure
        finally:
            self._depth = 0

    # -- statements -------------------------------------------------------
    def execute(self, sql: str, parameters: Sequence[Any] | dict[str, Any] = ()) -> None:
        """Run a statement that returns nothing."""
        try:
            self.connection.execute(sql, parameters)
        except sqlite3.Error as failure:
            raise StorageError("statement failed", reason=str(failure), sql=sql) from failure

    def execute_returning_id(
        self, sql: str, parameters: Sequence[Any] | dict[str, Any] = ()
    ) -> int:
        """Run an insert and return its rowid."""
        try:
            cursor = self.connection.execute(sql, parameters)
        except sqlite3.Error as failure:
            raise StorageError("statement failed", reason=str(failure), sql=sql) from failure
        return int(cursor.lastrowid or 0)

    def query(self, sql: str, parameters: Sequence[Any] | dict[str, Any] = ()) -> list[sqlite3.Row]:
        """Run a read and return every row."""
        try:
            return list(self.connection.execute(sql, parameters))
        except sqlite3.Error as failure:
            raise StorageError("query failed", reason=str(failure), sql=sql) from failure

    def query_one(
        self, sql: str, parameters: Sequence[Any] | dict[str, Any] = ()
    ) -> sqlite3.Row | None:
        """Run a read and return the first row, or ``None``."""
        rows = self.query(sql, parameters)
        return rows[0] if rows else None

    def scalar(self, sql: str, parameters: Sequence[Any] | dict[str, Any] = ()) -> Any:
        """Run a read and return the first column of the first row, or ``None``."""
        row = self.query_one(sql, parameters)
        return None if row is None else row[0]
