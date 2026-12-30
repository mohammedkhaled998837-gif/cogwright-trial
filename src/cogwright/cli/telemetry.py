"""What the command line tells the outside world: counters and crashes.

Kept out of the entry point because it is a subject of its own - what is counted, where a
crash is written, and what happens when either fails - and because the entry point is
easier to read without it.
"""

from __future__ import annotations

import traceback

from cogwright import __version__
from cogwright.config import Settings
from cogwright.logging_setup import get_logger
from cogwright.observability.errors import install_error_reporting, is_crash
from cogwright.observability.metrics import record
from cogwright.specs.clock import SystemClock, to_iso
from cogwright.store.crashes import CrashRepository
from cogwright.store.database import Database, DatabaseConfig
from cogwright.store.migrations import apply

#: The settings the current invocation resolved, so the counter and the crash record land in
#: the database the command actually used. ``--db`` on the command line wins over the
#: environment, and a counter written to the wrong file is a counter nobody scrapes.
_active: Settings | None = None


def remember(settings: Settings | None) -> None:
    """Remember the settings this invocation resolved, or forget the last one."""
    global _active
    _active = settings


def settings_now() -> Settings:
    """The settings this invocation resolved, or the environment when none did.

    ``--version`` and ``--help`` never reach the group callback, so nothing is resolved
    and nothing should be counted.
    """
    return _active if _active is not None else Settings.from_env()


def record_metric(settings: Settings, command: str, status: int, seconds: float) -> None:
    """Write the counter to the file, so a scrape in another process sees it.

    Best effort: a command that failed because the database is unreadable must not fail a
    second time while recording that it failed.
    """
    try:
        if not settings.db_path.exists():
            # A command that answered without a database (--version, --help) must not
            # create one just to count itself.
            return
        database = Database(DatabaseConfig(path=settings.db_path))
        database.open()
        try:
            apply(database, SystemClock())
            record(database, command=command, status=status, seconds=seconds)
        finally:
            database.close()
    except Exception:
        get_logger("cogwright.cli").debug("the command counter could not be written")


def record_crash(reference: str, command: str, crash: BaseException) -> None:
    """Store the crash so tomorrow's question can be answered.

    Best effort on purpose: the database may be exactly what broke, and a CLI that
    cannot report its own crash because it cannot reach the file is worse than one that
    only logs it. The log line above is always written first.
    """
    try:
        settings = settings_now()
        database = Database(DatabaseConfig(path=settings.db_path))
        database.open()
        try:
            apply(database, SystemClock())
            CrashRepository(database).add(
                crash_id=reference,
                command=command,
                message=f"{type(crash).__name__}: {crash}",
                traceback="".join(
                    traceback.format_exception(type(crash), crash, crash.__traceback__)
                ),
                actor=settings.actor,
                occurred_at=to_iso(SystemClock().now()),
            )
        finally:
            database.close()
    except Exception:
        get_logger("cogwright.cli").debug("the crash could not be stored", reference=reference)


def report_crash(command: str, crash: BaseException) -> None:
    """Send the crash to the configured monitor, when there is one.

    Best effort like the local record: a monitor that cannot be reached must not turn
    one failure into two.
    """
    try:
        settings = settings_now()
        reporter = install_error_reporting(
            settings.sentry_dsn, release=__version__, environment=settings.environment
        )
        if reporter is not None and is_crash(crash):
            reporter.capture(crash, command=command, actor=settings.actor)
            reporter.flush()
    except Exception:
        get_logger("cogwright.cli").debug("the crash could not be reported", command=command)
