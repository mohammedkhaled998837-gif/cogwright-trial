"""Month arithmetic clamps to real days, which is what a warranty needs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from cogwright.specs.calendar import add_months, days_between
from cogwright.specs.errors import ValidationError

UTC = timezone.utc


def test_adding_months_keeps_the_day_when_it_exists() -> None:
    start = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)
    assert add_months(start, 3) == datetime(2026, 4, 15, 9, 30, tzinfo=UTC)


def test_the_end_of_a_month_clamps_to_a_real_day() -> None:
    start = datetime(2026, 8, 31, 0, 0, tzinfo=UTC)
    assert add_months(start, 3) == datetime(2026, 11, 30, 0, 0, tzinfo=UTC)


def test_a_leap_day_clamps_to_the_twenty_eighth() -> None:
    start = datetime(2024, 2, 29, 12, 0, tzinfo=UTC)
    assert add_months(start, 12) == datetime(2025, 2, 28, 12, 0, tzinfo=UTC)


def test_adding_across_a_year_boundary() -> None:
    start = datetime(2026, 11, 30, 6, 0, tzinfo=UTC)
    assert add_months(start, 3) == datetime(2027, 2, 28, 6, 0, tzinfo=UTC)


def test_naive_instants_are_refused() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        add_months(datetime(2026, 1, 1), 1)  # noqa: DTZ001 - the naive case is the point
    with pytest.raises(ValidationError, match="timezone-aware"):
        days_between(datetime(2026, 1, 1), datetime(2026, 1, 2))  # noqa: DTZ001


def test_days_between_counts_whole_days_and_can_be_negative() -> None:
    start = datetime(2026, 3, 1, tzinfo=UTC)
    assert days_between(start, start + timedelta(days=30)) == 30
    assert days_between(start, start - timedelta(days=1)) == -1
