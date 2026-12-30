"""Timestamps are UTC, millisecond-precise and read back exactly."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from cogwright.specs.clock import FixedClock, SystemClock, from_iso, to_iso, utc_now_iso
from cogwright.specs.errors import ValidationError

INSTANT = datetime(2026, 3, 4, 5, 6, 7, 890_000, tzinfo=timezone.utc)


def test_iso_round_trip_is_lossless() -> None:
    assert to_iso(INSTANT) == "2026-03-04T05:06:07.890Z"
    assert from_iso("2026-03-04T05:06:07.890Z") == INSTANT


def test_to_iso_converts_an_offset_to_utc() -> None:
    cairo = timezone(timedelta(hours=2))
    moment = datetime(2026, 3, 4, 7, 6, 7, 890_000, tzinfo=cairo)
    assert to_iso(moment) == "2026-03-04T05:06:07.890Z"


def test_naive_timestamps_are_refused() -> None:
    with pytest.raises(ValidationError, match="timezone-aware"):
        to_iso(datetime(2026, 3, 4, 5, 6, 7))  # noqa: DTZ001 - the naive case is the point
    with pytest.raises(ValidationError, match="timezone-aware"):
        FixedClock(datetime(2026, 3, 4, 5, 6, 7))  # noqa: DTZ001 - the naive case is the point


@pytest.mark.parametrize(
    "text",
    [
        "2026-03-04 05:06:07.890Z",
        "2026-03-04T05:06:07Z",
        "not a timestamp",
        "2026-03-04T05:06:07.89Z",
    ],
)
def test_from_iso_refuses_anything_it_did_not_write(text: str) -> None:
    with pytest.raises(ValidationError):
        from_iso(text)


def test_fixed_clock_returns_its_instant_and_can_advance() -> None:
    clock = FixedClock(INSTANT)
    assert utc_now_iso(clock) == "2026-03-04T05:06:07.890Z"
    assert clock.advance(timedelta(days=1)).now() == INSTANT + timedelta(days=1)
    assert clock.now() == INSTANT


def test_system_clock_is_aware_utc_and_millisecond_precise() -> None:
    now = SystemClock().now()
    assert now.tzinfo is timezone.utc
    assert now.microsecond % 1000 == 0
