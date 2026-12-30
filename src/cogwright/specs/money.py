"""Exact money: integer minor units, one currency per amount, no rounding surprises.

Cogwright never stores a float and never stores a `Decimal` for an amount. An
amount is a whole number of minor units (cents for USD) plus the ISO 4217 code of
the currency it belongs to. That makes sums exact, comparisons exact, and the
database portable.

Two operations need a rounding decision, and both state it:

* `Money.scaled` multiplies by a rate (a tax rate, a markup) and rounds half up at
  the minor unit, which is the convention the invoices in this domain follow.
* `Money.allocate` splits a total across weights without losing or inventing a
  minor unit; the largest-remainder method decides who gets the odd cent.

Adding two different currencies is an error, not a conversion: Cogwright holds no
exchange rates and will not invent one.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from cogwright.specs.errors import MoneyError

#: ISO 4217 exponent per currency: how many digits a minor unit has.
CURRENCY_EXPONENTS: dict[str, int] = {
    "AED": 2,
    "AUD": 2,
    "BHD": 3,
    "BRL": 2,
    "CAD": 2,
    "CHF": 2,
    "CLP": 0,
    "CNY": 2,
    "CZK": 2,
    "DKK": 2,
    "EGP": 2,
    "EUR": 2,
    "GBP": 2,
    "HKD": 2,
    "HUF": 2,
    "IDR": 2,
    "ILS": 2,
    "INR": 2,
    "ISK": 0,
    "JOD": 3,
    "JPY": 0,
    "KES": 2,
    "KRW": 0,
    "KWD": 3,
    "MAD": 2,
    "MXN": 2,
    "MYR": 2,
    "NGN": 2,
    "NOK": 2,
    "NZD": 2,
    "OMR": 3,
    "PHP": 2,
    "PKR": 2,
    "PLN": 2,
    "QAR": 2,
    "RON": 2,
    "SAR": 2,
    "SEK": 2,
    "SGD": 2,
    "THB": 2,
    "TND": 3,
    "TRY": 2,
    "TWD": 2,
    "USD": 2,
    "VND": 0,
    "ZAR": 2,
}

_CURRENCY_PATTERN = re.compile(r"^[A-Z]{3}$")
_AMOUNT_PATTERN = re.compile(r"^(?P<sign>[+-])?(?P<whole>\d{1,15})(?:\.(?P<fraction>\d+))?$")


def exponent_of(currency: str) -> int:
    """Minor-unit digits for a currency, refusing anything Cogwright cannot price."""
    normalised = currency.strip().upper()
    if not _CURRENCY_PATTERN.fullmatch(normalised):
        raise MoneyError("currency must be a three-letter ISO 4217 code", currency=currency)
    try:
        return CURRENCY_EXPONENTS[normalised]
    except KeyError as missing:
        raise MoneyError(
            "currency is not in the supported ISO 4217 table",
            currency=normalised,
        ) from missing


@dataclass(frozen=True, order=True)
class Money:
    """An exact amount: `minor` units of `currency`."""

    minor: int
    currency: str = "USD"

    def __post_init__(self) -> None:
        if isinstance(self.minor, bool) or not isinstance(self.minor, int):
            raise MoneyError("money is stored as an integer count of minor units")
        exponent_of(self.currency)
        object.__setattr__(self, "currency", self.currency.strip().upper())

    # -- construction -----------------------------------------------------
    @classmethod
    def zero(cls, currency: str = "USD") -> Money:
        return cls(0, currency)

    @classmethod
    def parse(cls, text: str, currency: str = "USD") -> Money:
        """Read a decimal amount, refusing more fractional digits than exist."""
        exponent = exponent_of(currency)
        cleaned = text.strip().replace(",", "").replace(" ", "")
        match = _AMOUNT_PATTERN.match(cleaned)
        if match is None:
            raise MoneyError("amount is not a plain decimal number", text=text)
        fraction = match.group("fraction") or ""
        if len(fraction) > exponent:
            raise MoneyError(
                "amount has more fractional digits than the currency's minor unit",
                text=text,
                currency=currency,
                exponent=exponent,
            )
        scale = 10**exponent
        digits = int(match.group("whole")) * scale + int(fraction.ljust(exponent, "0") or "0")
        return cls(-digits if match.group("sign") == "-" else digits, currency)

    @classmethod
    def sum(cls, amounts: Iterable[Money], currency: str = "USD") -> Money:
        total = cls.zero(currency)
        for amount in amounts:
            total = total + amount
        return total

    # -- arithmetic -------------------------------------------------------
    def _require_same_currency(self, other: Money) -> None:
        if self.currency != other.currency:
            raise MoneyError(
                "cannot combine amounts in different currencies",
                left=self.currency,
                right=other.currency,
            )

    def __add__(self, other: Money) -> Money:
        self._require_same_currency(other)
        return Money(self.minor + other.minor, self.currency)

    def __sub__(self, other: Money) -> Money:
        self._require_same_currency(other)
        return Money(self.minor - other.minor, self.currency)

    def __neg__(self) -> Money:
        return Money(-self.minor, self.currency)

    def scaled(self, factor: Decimal) -> Money:
        """Multiply by an exact rate and round half up at the minor unit."""
        if not isinstance(factor, Decimal):
            raise MoneyError("rates must be Decimal, never float", factor=repr(factor))
        if not factor.is_finite():
            raise MoneyError("rate must be finite", factor=str(factor))
        product = (Decimal(self.minor) * factor).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        return Money(int(product), self.currency)

    def percentage(self, percent: Decimal) -> Money:
        """Apply a percentage rate, for example a 14.5% tax."""
        return self.scaled(percent / Decimal(100))

    def allocate(self, weights: Sequence[int]) -> list[Money]:
        """Split this amount across weights, losing nothing to rounding."""
        if not weights:
            raise MoneyError("cannot allocate across an empty set of weights")
        if any(isinstance(w, bool) or not isinstance(w, int) for w in weights):
            raise MoneyError("allocation weights must be integers")
        if any(w < 0 for w in weights):
            raise MoneyError("allocation weights must not be negative")
        total_weight = sum(weights)
        if total_weight == 0:
            raise MoneyError("allocation weights must not all be zero")

        sign = -1 if self.minor < 0 else 1
        magnitude = abs(self.minor)
        shares = [magnitude * weight // total_weight for weight in weights]
        remainders = [(magnitude * weight) % total_weight for weight in weights]
        leftover = magnitude - sum(shares)
        order = sorted(range(len(weights)), key=lambda index: (-remainders[index], index))
        for index in order[:leftover]:
            shares[index] += 1
        return [Money(sign * share, self.currency) for share in shares]

    def split_evenly(self, parts: int) -> list[Money]:
        """Split into `parts` amounts whose sum is exactly this amount."""
        if parts < 1:
            raise MoneyError("cannot split an amount into fewer than one part", parts=parts)
        return self.allocate([1] * parts)

    # -- predicates and rendering -----------------------------------------
    @property
    def is_zero(self) -> bool:
        return self.minor == 0

    @property
    def is_negative(self) -> bool:
        return self.minor < 0

    def as_decimal(self) -> Decimal:
        """The amount as an exact decimal in major units."""
        exponent = exponent_of(self.currency)
        return Decimal(self.minor).scaleb(-exponent)

    def render(self) -> str:
        """Fixed-point text with the currency's exact number of decimal places."""
        exponent = exponent_of(self.currency)
        sign = "-" if self.minor < 0 else ""
        magnitude = abs(self.minor)
        if exponent == 0:
            return f"{sign}{magnitude}"
        whole, fraction = divmod(magnitude, 10**exponent)
        return f"{sign}{whole}.{fraction:0{exponent}d}"

    def __str__(self) -> str:
        return f"{self.currency} {self.render()}"

    def to_json(self) -> dict[str, object]:
        return {"minor": self.minor, "currency": self.currency, "rendered": self.render()}


def parse_rate(text: str) -> Decimal:
    """Read a rate such as ``0.145`` or ``14.5`` without going through float."""
    try:
        rate = Decimal(text.strip())
    except (InvalidOperation, AttributeError) as invalid:
        raise MoneyError("rate is not a decimal number", text=text) from invalid
    if not rate.is_finite():
        raise MoneyError("rate must be finite", text=text)
    if rate < 0:
        raise MoneyError("rate must not be negative", text=text)
    return rate
