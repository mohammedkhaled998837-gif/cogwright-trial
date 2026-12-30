"""Helpers the money reports share: the name of a period, and nothing else."""

from __future__ import annotations

from cogwright.specs.errors import ValidationError


def period_label(month: str, span: str) -> str:
    """The name of the stretch of time a month belongs to: `2026-Q1`, or `2026`.

    Kept as one function so the quarter report, the year report and anything else that rolls
    months up name a period the same way, and so a mistyped span fails loudly here rather
    than quietly returning month labels under a quarter heading.
    """
    year, _, number = month.partition("-")
    if span == "year":
        return year
    if span == "quarter":
        return f"{year}-Q{(int(number) - 1) // 3 + 1}"
    raise ValidationError("a period is a quarter or a year", span=span)
