"""The pieces the report rows share: a margin, and a share of a whole."""

from __future__ import annotations

from cogwright.specs.money import Money


class _Margined:
    """A row that carries what it earned and what it cost, and the margin between them."""

    revenue: Money
    margin: Money

    @property
    def margin_percent(self) -> float:
        """The margin as a share of what was charged, to one decimal place."""
        if self.revenue.minor == 0:
            return 0.0
        return round(100 * self.margin.minor / self.revenue.minor, 1)


def _share(part: str, whole: str, doc: str) -> property:
    """A share of a total as a property, refusing to divide by an empty total."""

    def get(self: object) -> float:
        total = int(getattr(self, whole))
        if total == 0:
            return 0.0
        return int(getattr(self, part)) / total

    get.__doc__ = doc
    return property(get)


def _difference(left: str, right: str, doc: str) -> property:
    """One money field less another, in the currency the left one is kept in."""

    def get(self: object) -> Money:
        first: Money = getattr(self, left)
        second: Money = getattr(self, right)
        return Money(first.minor - second.minor, first.currency)

    get.__doc__ = doc
    return property(get)
