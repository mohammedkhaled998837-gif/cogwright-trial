"""Time, injected instead of read from the wall.

Every record that carries a timestamp takes its time from a `Clock`. Production
wires `SystemClock`; a test wires `FixedClock` and asserts on exact strings. That
is the whole reason the domain never calls `datetime.now()` itself.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Protocol
from zoneinfo import ZoneInfo

from cogwright.specs.errors import ValidationError

ISO_FORMAT = "%Y-%m-%dT%H:%M:%S.%f"
#: The calendar the shop reads its days in, when nobody says otherwise.
SHOP_ZONE = "UTC"

ISO_PATTERN = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})\.(\d{3})Z$")


class Clock(Protocol):
    """A source of the current instant, always timezone-aware and in UTC."""

    @property
    def zone(self) -> str:
        """The calendar the shop reads its days in."""
        ...

    def now(self) -> datetime:
        """The current instant."""
        ...

    def today(self) -> date:
        """The shop's calendar day at that instant."""
        ...


class SystemClock:
    """The real clock, truncated to milliseconds so stored values stay comparable."""

    def __init__(self, zone: str = SHOP_ZONE) -> None:
        self.zone = zone

    def now(self) -> datetime:
        current = datetime.now(tz=timezone.utc)
        return current.replace(microsecond=(current.microsecond // 1000) * 1000)

    def today(self) -> date:
        """The shop's calendar day right now."""
        return day_of(self.now(), self.zone)


@dataclass(frozen=True)
class FixedClock:
    """A clock frozen at one instant, for deterministic records and tests."""

    instant: datetime
    zone: str = SHOP_ZONE

    def __post_init__(self) -> None:
        if self.instant.tzinfo is None:
            raise ValidationError("FixedClock requires a timezone-aware instant")

    def now(self) -> datetime:
        return self.instant

    def today(self) -> date:
        """The shop's calendar day at this instant."""
        return day_of(self.instant, self.zone)

    def advance(self, delta: timedelta) -> FixedClock:
        return FixedClock(self.instant + delta)


def to_iso(moment: datetime) -> str:
    """Store every instant as UTC ISO 8601 with millisecond precision and a Z."""
    if moment.tzinfo is None:
        raise ValidationError("timestamps must be timezone-aware")
    utc = moment.astimezone(timezone.utc)
    return utc.strftime(ISO_FORMAT)[:-3] + "Z"


def from_iso(text: str) -> datetime:
    """Read a stored instant back, refusing anything Cogwright did not write."""
    match = ISO_PATTERN.match(text)
    if match is None:
        raise ValidationError("timestamp is not in ISO 8601 form with Z", text=text)
    year, month, day, hour, minute, second, millis = (int(part) for part in match.groups())
    return datetime(year, month, day, hour, minute, second, millis * 1000, tzinfo=timezone.utc)


def utc_now_iso(clock: Clock) -> str:
    """Convenience for the common 'stamp this record now' call."""
    return to_iso(clock.now())


def day_of(moment: datetime, zone: str = SHOP_ZONE) -> date:
    """The calendar day an instant falls on, in the zone the shop reads its days in.

    A timestamp is stored in UTC, and a UTC day is not the shop's day: a payment taken at ten
    in the evening in Cairo is stored as the next day in UTC, so a report that compares the
    stored day with the operator's date loses it. Every day comparison goes through here.
    """
    if moment.tzinfo is None:
        raise ValidationError("timestamps must be timezone-aware")
    return moment.astimezone(ZoneInfo(zone)).date()


def start_of_day(day: date, zone: str = SHOP_ZONE) -> datetime:
    """The first instant of a calendar day in the shop's zone, as a comparable instant."""
    return datetime(day.year, day.month, day.day, tzinfo=ZoneInfo(zone))


def start_of_next_day(day: date, zone: str = SHOP_ZONE) -> datetime:
    """The first instant of the day after, which is the exclusive end of a one-day window."""
    return start_of_day(day + timedelta(days=1), zone)


def zone_shift(instant: datetime) -> str:
    """The offset of an instant's own zone as SQLite's date modifier, such as `+120 minutes`.

    A query that groups by a stored UTC date needs the shop's offset to group by the shop's day.
    The offset is read at the instant it is asked for, so a window that spans a daylight-saving
    change is grouped by the offset in force when it opens.
    """
    offset = instant.utcoffset()
    if offset is None:
        raise ValidationError("timestamps must be timezone-aware")
    minutes = int(offset.total_seconds() // 60)
    return f"{minutes:+d} minutes"
