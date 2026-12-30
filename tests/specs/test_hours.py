"""Durations are exact to a hundredth of an hour."""

from __future__ import annotations

from decimal import Decimal

import pytest

from cogwright.specs.errors import ValidationError
from cogwright.specs.hours import Hours


def test_parse_accepts_whole_and_fractional_hours() -> None:
    assert Hours.parse("2").hundredths == 200
    assert Hours.parse("1.5").hundredths == 150
    assert Hours.parse("1.25").hundredths == 125
    assert Hours.parse("1.25h").hundredths == 125
    assert Hours.parse("-0.75").hundredths == -75


def test_parse_refuses_finer_than_a_hundredth() -> None:
    with pytest.raises(ValidationError, match="plain decimal"):
        Hours.parse("1.234")


def test_from_decimal_requires_an_exact_conversion() -> None:
    assert Hours.from_decimal(Decimal("2.75")).hundredths == 275
    with pytest.raises(ValidationError, match="finer than"):
        Hours.from_decimal(Decimal("1.234"))
    with pytest.raises(ValidationError, match="Decimal"):
        Hours.from_decimal(1.5)  # type: ignore[arg-type]


def test_decimal_and_minutes_views() -> None:
    duration = Hours.parse("1.25")
    assert duration.as_decimal() == Decimal("1.25")
    assert duration.minutes == 75


def test_addition_subtraction_and_negation() -> None:
    assert Hours.parse("1.25") + Hours.parse("0.75") == Hours.parse("2")
    assert Hours.parse("2") - Hours.parse("0.25") == Hours.parse("1.75")
    assert (-Hours.parse("1.5")).render() == "-1.50"


def test_rendering_always_shows_two_places() -> None:
    assert Hours.parse("3").render() == "3.00"
    assert str(Hours.parse("0.05")) == "0.05h"


def test_range_is_enforced() -> None:
    with pytest.raises(ValidationError, match="out of range"):
        Hours(10_000_000_001)


def test_hundredths_must_be_an_integer() -> None:
    with pytest.raises(ValidationError, match="integer"):
        Hours(1.5)  # type: ignore[arg-type]


def test_ordering_follows_duration() -> None:
    assert Hours.parse("1.00") < Hours.parse("1.01")
    assert Hours.zero().is_zero
    assert Hours.parse("-1").is_negative


def test_json_view_carries_both_forms() -> None:
    assert Hours.parse("1.25").to_json() == {"hundredths": 125, "rendered": "1.25"}


def test_from_decimal_refuses_a_non_finite_duration() -> None:
    with pytest.raises(ValidationError, match="finite"):
        Hours.from_decimal(Decimal("NaN"))
