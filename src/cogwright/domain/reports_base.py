"""The pieces every report shares: the clock, the currency and the window.

A report reads the shop's own numbers and never writes. The helpers here are what each
family of reports needs before it can answer: money in the shop's currency, and a window
checked before a query runs.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from cogwright.specs.calendar import as_of_moment
from cogwright.specs.clock import Clock, to_iso
from cogwright.specs.errors import ValidationError
from cogwright.specs.money import Money
from cogwright.store.database import Database
from cogwright.store.reports_cash import CashQueries

#: The longest window a report will read, in days. Past this a request is a typo, not a report.
MAX_WINDOW_DAYS = 3650


class ReportBase:
    """What every report family needs: a database, a clock, a currency."""

    def __init__(self, database: Database, clock: Clock, currency: str = "USD") -> None:
        self.database = database
        self.clock = clock
        self.currency = currency
        self._queries = CashQueries(database, clock.zone)

    def _money(self, minor: int | None) -> Money:
        return Money(int(minor or 0), self.currency)

    def _window(self, since: str | None, until: str | None) -> tuple[str | None, str | None]:
        """A start and an end for a money window, checked before any query runs.

        The end is exclusive, so two windows that meet at midnight share no movement: a
        quarter is `2026-01-01` to `2026-04-01`, and nothing is counted twice.
        """
        for label, value in (("since", since), ("until", until)):
            if value is not None and len(value) != 10:
                raise ValidationError(f"{label} must be a date like 2026-03-04", **{label: value})
        if since is not None and until is not None and since >= until:
            raise ValidationError("the window ends before it starts", since=since, until=until)
        return since, until

    def window_start(self, since: str | None, until: str | None, days: int) -> str:
        """Count complete shop days backwards from the report's own endpoint."""
        self._window(since, until)
        if not 1 <= days <= MAX_WINDOW_DAYS:
            raise ValidationError(
                "the window must be at least one day and at most ten years", days=days
            )
        end = as_of_moment(until)
        exclusive = end.date() if end else self.clock.today() + timedelta(days=1)
        return max(since or "", (exclusive - timedelta(days=days)).isoformat())

    def _since(self, days: int, *, as_of: datetime | None = None) -> str:
        """The first instant of the window, refusing a window nobody meant to ask for.

        A report asks for a window in days, and a slipped digit turns ninety days into nine
        hundred: the query then scans years of history and answers a question nobody asked.
        Ten years is the ceiling, and past it the request is refused with the number in the
        error rather than answered slowly.
        """
        if days < 0:
            raise ValidationError("a window cannot run backwards", days=days)
        if days > MAX_WINDOW_DAYS:
            raise ValidationError(
                "that window is longer than a shop's history",
                days=days,
                limit=MAX_WINDOW_DAYS,
            )
        moment = self.clock.now() if as_of is None else as_of
        return to_iso(moment - timedelta(days=days))


__all__ = ["ReportBase"]
