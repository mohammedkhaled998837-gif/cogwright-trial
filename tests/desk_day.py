"""The test desk opens on a known day and runs at normal speed."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone, tzinfo
from time import monotonic_ns

DESK_OPENS = datetime(2026, 12, 30, 9, tzinfo=timezone.utc)
_STARTED = monotonic_ns()


def desk_now() -> datetime:
    elapsed_ms = (monotonic_ns() - _STARTED) // 1_000_000
    return DESK_OPENS + timedelta(milliseconds=elapsed_ms)


class DeskDateTime(datetime):
    """Give the release ledger the same clock as its reader."""

    @classmethod
    def now(cls, tz: tzinfo | None = None) -> DeskDateTime:
        return cls.fromtimestamp(desk_now().timestamp(), tz=tz)
