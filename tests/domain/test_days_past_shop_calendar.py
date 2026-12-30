"""How late a bill is, counted in the shop's days rather than in twenty-four hour periods."""

from __future__ import annotations

from datetime import datetime, timezone

from cogwright.domain.report_types import days_past

#: A bill due at nine in the evening UTC on the fourth of March.
DUE = "2026-03-04T21:00:00.000Z"


def test_a_bill_due_last_night_is_one_day_late_after_the_shop_midnight() -> None:
    """At half past midnight in Cairo the shop is on a new day and the bill is a day late there,
    while the UTC clock still reads the same evening and calls it nothing."""
    moment = datetime(2026, 3, 4, 22, 40, tzinfo=timezone.utc)

    assert days_past(DUE, moment) == 0
    assert days_past(DUE, moment, "Africa/Cairo") == 1


def test_a_bill_due_yesterday_morning_is_one_day_late_in_the_morning() -> None:
    """Calendar days, not periods: nine in the morning is enough for one whole day late."""
    due = "2026-03-03T05:00:00.000Z"
    moment = datetime(2026, 3, 4, 9, 0, tzinfo=timezone.utc)

    assert days_past(due, moment) == 1
