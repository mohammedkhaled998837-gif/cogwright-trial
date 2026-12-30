"""Exact durations: hundredths of an hour, never a float.

Labour is billed in quarter hours, running-hour meters report one decimal, and a
maintenance interval is expressed in whole hours. All three fit in hundredths of
an hour, so one value type covers them and no conversion can lose a minute on the
way to an invoice.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from cogwright.specs.errors import ValidationError

_HOURS_PATTERN = re.compile(r"^(?P<sign>[+-])?(?P<whole>\d{1,9})(?:\.(?P<fraction>\d{1,2}))?$")

#: A hundred million hours: far past any plausible reading, and small enough that
#: sums cannot overflow a SQLite INTEGER.
MAX_HUNDREDTHS = 10_000_000_000


@dataclass(frozen=True, order=True)
class Hours:
    """A duration in hundredths of an hour."""

    hundredths: int

    def __post_init__(self) -> None:
        if isinstance(self.hundredths, bool) or not isinstance(self.hundredths, int):
            raise ValidationError("hours are stored as an integer count of hundredths")
        if abs(self.hundredths) > MAX_HUNDREDTHS:
            raise ValidationError(
                "duration is out of range",
                hundredths=self.hundredths,
                maximum=MAX_HUNDREDTHS,
            )

    @classmethod
    def zero(cls) -> Hours:
        return cls(0)

    @classmethod
    def parse(cls, text: str) -> Hours:
        """Read ``1``, ``1.5`` or ``1.25``; refuse anything finer than a hundredth."""
        cleaned = text.strip().rstrip("h")
        match = _HOURS_PATTERN.match(cleaned)
        if match is None:
            raise ValidationError("duration is not a plain decimal number of hours", text=text)
        fraction = (match.group("fraction") or "").ljust(2, "0")
        magnitude = int(match.group("whole")) * 100 + int(fraction)
        return cls(-magnitude if match.group("sign") == "-" else magnitude)

    @classmethod
    def from_decimal(cls, value: Decimal) -> Hours:
        """Convert a decimal duration, refusing anything that is not exact."""
        if not isinstance(value, Decimal):
            raise ValidationError("durations must be Decimal, never float")
        if not value.is_finite():
            raise ValidationError("duration must be finite", value=str(value))
        scaled = value * 100
        if scaled != scaled.to_integral_value():
            raise ValidationError(
                "duration is finer than one hundredth of an hour",
                value=str(value),
            )
        return cls(int(scaled))

    def as_decimal(self) -> Decimal:
        return Decimal(self.hundredths) / Decimal(100)

    @property
    def minutes(self) -> int:
        return self.hundredths * 60 // 100

    @property
    def is_zero(self) -> bool:
        return self.hundredths == 0

    @property
    def is_negative(self) -> bool:
        return self.hundredths < 0

    def __add__(self, other: Hours) -> Hours:
        return Hours(self.hundredths + other.hundredths)

    def __sub__(self, other: Hours) -> Hours:
        return Hours(self.hundredths - other.hundredths)

    def __neg__(self) -> Hours:
        return Hours(-self.hundredths)

    def render(self) -> str:
        sign = "-" if self.hundredths < 0 else ""
        whole, fraction = divmod(abs(self.hundredths), 100)
        return f"{sign}{whole}.{fraction:02d}"

    def __str__(self) -> str:
        return f"{self.render()}h"

    def to_json(self) -> dict[str, object]:
        return {"hundredths": self.hundredths, "rendered": self.render()}
