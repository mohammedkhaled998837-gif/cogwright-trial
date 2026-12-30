"""Money arithmetic is exact, currency-safe and never silently rounds."""

from __future__ import annotations

from decimal import Decimal

import pytest

from cogwright.specs.errors import MoneyError
from cogwright.specs.money import Money, exponent_of, parse_rate


def test_parse_reads_plain_and_grouped_decimals() -> None:
    assert Money.parse("1234.56").minor == 123456
    assert Money.parse("1,234.56").minor == 123456
    assert Money.parse("-7").minor == -700
    assert Money.parse("+0.05").minor == 5


def test_parse_refuses_more_fractional_digits_than_the_currency_has() -> None:
    with pytest.raises(MoneyError, match="fractional"):
        Money.parse("1.005")
    with pytest.raises(MoneyError, match="fractional"):
        Money.parse("0.5", "JPY")


def test_parse_refuses_non_numeric_text() -> None:
    with pytest.raises(MoneyError, match="plain decimal"):
        Money.parse("twelve dollars")


def test_zero_decimal_currency_keeps_whole_units() -> None:
    assert Money.parse("1500", "JPY").render() == "1500"
    assert Money.parse("1500", "JPY").minor == 1500


def test_three_decimal_currency_keeps_three_places() -> None:
    assert Money.parse("1.234", "KWD").minor == 1234
    assert Money.parse("1.234", "KWD").render() == "1.234"


def test_rendering_is_fixed_point() -> None:
    assert Money(5).render() == "0.05"
    assert Money(-5).render() == "-0.05"
    assert str(Money(123456)) == "USD 1234.56"


def test_addition_and_subtraction_are_exact() -> None:
    total = Money(10) + Money(20) - Money(5)
    assert total == Money(25)


def test_adding_another_currency_is_refused() -> None:
    with pytest.raises(MoneyError, match="different currencies"):
        Money(100, "USD") + Money(100, "EUR")


def test_unknown_currency_is_refused() -> None:
    with pytest.raises(MoneyError, match="supported ISO 4217"):
        Money(1, "XYZ")


def test_currency_is_normalised_to_uppercase() -> None:
    assert Money(1, "usd").currency == "USD"


def test_currency_must_be_three_letters() -> None:
    with pytest.raises(MoneyError, match="three-letter"):
        exponent_of("US")


def test_minor_units_must_be_an_integer() -> None:
    with pytest.raises(MoneyError, match="integer"):
        Money(1.5)  # type: ignore[arg-type]


def test_scaling_rounds_half_up_at_the_minor_unit() -> None:
    assert Money(1000).scaled(Decimal("0.145")) == Money(145)
    assert Money(5).scaled(Decimal("0.5")) == Money(3)
    assert Money(-5).scaled(Decimal("0.5")) == Money(-3)


def test_scaling_refuses_floats() -> None:
    with pytest.raises(MoneyError, match="Decimal"):
        Money(100).scaled(0.5)  # type: ignore[arg-type]


def test_percentage_applies_a_rate_in_percent() -> None:
    assert Money(20000).percentage(Decimal("14.5")) == Money(2900)


def test_allocation_never_loses_a_minor_unit() -> None:
    shares = Money(100).allocate([1, 1, 1])
    assert [share.minor for share in shares] == [34, 33, 33]
    assert sum(share.minor for share in shares) == 100


def test_allocation_respects_weights() -> None:
    shares = Money(1000).allocate([3, 2, 1])
    assert [share.minor for share in shares] == [500, 333, 167]


def test_allocation_of_a_negative_amount_keeps_the_sign() -> None:
    shares = Money(-100).allocate([1, 1, 1])
    assert [share.minor for share in shares] == [-34, -33, -33]


def test_allocation_requires_positive_weights() -> None:
    with pytest.raises(MoneyError, match="all be zero"):
        Money(10).allocate([0, 0])
    with pytest.raises(MoneyError, match="negative"):
        Money(10).allocate([1, -1])
    with pytest.raises(MoneyError, match="empty"):
        Money(10).allocate([])


def test_split_evenly_covers_the_whole_amount() -> None:
    assert [share.minor for share in Money(10).split_evenly(3)] == [4, 3, 3]
    with pytest.raises(MoneyError, match="fewer than one"):
        Money(10).split_evenly(0)


def test_sum_across_an_iterable() -> None:
    assert Money.sum([Money(1), Money(2), Money(3)]) == Money(6)
    assert Money.sum([]) == Money(0)


def test_decimal_view_is_exact() -> None:
    assert Money(1234).as_decimal() == Decimal("12.34")


def test_parse_rate_accepts_plain_decimals_only() -> None:
    assert parse_rate("0.145") == Decimal("0.145")
    with pytest.raises(MoneyError, match="not a decimal"):
        parse_rate("14,5%")
    with pytest.raises(MoneyError, match="negative"):
        parse_rate("-1")
    with pytest.raises(MoneyError, match="finite"):
        parse_rate("NaN")


def test_json_view_carries_both_forms() -> None:
    assert Money(1234).to_json() == {"minor": 1234, "currency": "USD", "rendered": "12.34"}


def test_negation_and_predicates() -> None:
    assert (-Money(500)).minor == -500
    assert Money(0).is_zero
    assert Money(-1).is_negative
    assert not Money(1).is_negative


def test_scaling_refuses_a_non_finite_rate() -> None:
    with pytest.raises(MoneyError, match="finite"):
        Money(100).scaled(Decimal("NaN"))
    with pytest.raises(MoneyError, match="finite"):
        Money(100).scaled(Decimal("Infinity"))


def test_allocation_refuses_non_integer_weights() -> None:
    with pytest.raises(MoneyError, match="integers"):
        Money(100).allocate([1.5, 1])  # type: ignore[list-item]
    with pytest.raises(MoneyError, match="integers"):
        Money(100).allocate([True, 1])


def test_a_zero_decimal_currency_has_no_fraction_in_its_decimal_view() -> None:
    assert Money(1500, "JPY").as_decimal() == Decimal("1500")
