"""The shop's day is not the UTC day, and every day comparison has to know that."""

from __future__ import annotations

from datetime import date, datetime, timezone

from cogwright.specs.clock import FixedClock, SystemClock, day_of, start_of_day, start_of_next_day

#: Ten in the evening in Cairo on the fourth of March is already the fifth in UTC.
LATE_EVENING = datetime(2026, 3, 4, 22, 30, tzinfo=timezone.utc)


def test_the_same_instant_is_two_different_days() -> None:
    """This is the bug in one line: the UTC day and the shop's day disagree after 22:00 Cairo."""
    assert day_of(LATE_EVENING) == date(2026, 3, 4)
    assert day_of(LATE_EVENING, "Africa/Cairo") == date(2026, 3, 5)


def test_a_day_starts_at_midnight_in_the_shop_zone_not_in_utc() -> None:
    """A window on the fifth opens at 22:00 UTC on the fourth, which is midnight in Cairo."""
    opens = start_of_day(date(2026, 3, 5), "Africa/Cairo")
    assert opens == datetime(2026, 3, 4, 22, 0, tzinfo=timezone.utc)
    assert start_of_next_day(date(2026, 3, 5), "Africa/Cairo") == datetime(
        2026, 3, 5, 22, 0, tzinfo=timezone.utc
    )


def test_a_clock_carries_the_zone_it_reads_days_in() -> None:
    """The zone travels with the clock, so no report has to be told it twice."""
    assert FixedClock(LATE_EVENING, "Africa/Cairo").today() == date(2026, 3, 5)
    assert FixedClock(LATE_EVENING).today() == date(2026, 3, 4)
    assert SystemClock("Africa/Cairo").zone == "Africa/Cairo"
