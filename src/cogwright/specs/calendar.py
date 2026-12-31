"""Calendar arithmetic the domain needs and the standard library does not have.

Adding months is the only operation here, and it is subtle: a warranty that starts
on 31 August and runs three months ends on 30 November, not on a date that does not
exist. Clamping to the last day of the target month is the behaviour every service
contract in this domain expects, so it is written down once and tested.
"""

from __future__ import annotations

import calendar
from datetime import date, datetime, time, timedelta, timezone

from cogwright.specs.clock import day_of, from_iso, start_of_next_day
from cogwright.specs.errors import ValidationError


def add_months(moment: datetime, months: int) -> datetime:
    """The same instant `months` calendar months later, clamped to a real day."""
    if moment.tzinfo is None:
        raise ValidationError("calendar arithmetic needs a timezone-aware instant")
    total = (moment.year * 12 + moment.month - 1) + months
    year, month_index = divmod(total, 12)
    month = month_index + 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(moment.day, last_day)
    return moment.replace(year=year, month=month, day=day)


def days_between(start: datetime, end: datetime) -> int:
    """Whole days from `start` to `end`, which may be negative."""
    if start.tzinfo is None or end.tzinfo is None:
        raise ValidationError("day arithmetic needs timezone-aware instants")
    delta = end.astimezone(timezone.utc) - start.astimezone(timezone.utc)
    return int(delta / timedelta(days=1))


def as_of_moment(text: str | None) -> datetime | None:
    """Read a `YYYY-MM-DD` date as midnight UTC, or None for the current instant.

    One reader for every report that can be asked about a past day, so two reports cannot
    disagree about what "as of 2026-03-04" means.
    """
    if text is None:
        return None
    try:
        day = date.fromisoformat(text.strip())
    except ValueError as invalid:
        raise ValidationError("as-of must be a date like 2026-03-04", text=text) from invalid
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def report_cutoff(text: str | None, zone: str) -> datetime | None:
    """Last stored instant of the requested shop day, including a clock change."""
    parsed = as_of_moment(text)
    if parsed is None:
        return None
    end = start_of_next_day(parsed.date(), zone).astimezone(timezone.utc)
    return end - timedelta(milliseconds=1)


def cap_window(until: str | None, as_of: datetime | None, zone: str) -> str | None:
    """Earlier of the exclusive end date and the day after an inclusive cutoff."""
    if as_of is None:
        return until
    end = (day_of(as_of, zone) + timedelta(days=1)).isoformat()
    return min(until, end) if until else end


def report_cutoff_before(until: str | None, zone: str) -> datetime | None:
    """Last instant before an exclusive shop date."""
    end = as_of_moment(until)
    if end is None:
        return None
    return report_cutoff((end.date() - timedelta(days=1)).isoformat(), zone)


def shop_date(stamp: str, zone: str) -> str:
    """Display stored instants in the same calendar as the report window."""
    return stamp if len(stamp) <= 10 else day_of(from_iso(stamp), zone).isoformat()
