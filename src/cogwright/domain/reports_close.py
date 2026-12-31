"""The close and the book: what a month, a quarter or a site was worth.

The close adds up a period; the book says who the money belongs to. Both read the same
movements, so they live together rather than beside the throughput reports.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from cogwright.domain.report_money_types import (
    BookSiteRow,
)
from cogwright.domain.reports_book import BookReads
from cogwright.domain.reports_period import PeriodReports
from cogwright.specs.calendar import cap_window, report_cutoff_before
from cogwright.specs.clock import Clock
from cogwright.specs.money import Money


class CloseReports(PeriodReports, BookReads):
    """The close and the book, mixed into the report service."""

    #: Supplied by the report service this is mixed into.
    clock: Clock
    _window: Any
    aging_by_site: Any
    cash_by_month: Any
    cash_by_site: Any
    recoveries_by_month: Any
    recoveries_by_site: Any
    refunds_by_month: Any
    refunds_by_site: Any
    revenue_by_month: Any
    revenue_by_site: Any
    written_off_by_month: Any
    write_offs_by_month: Any
    written_off_by_site: Any
    _queries: Any
    currency: str

    _since: Callable[..., str]

    _money: Callable[[int | None], Money]

    def close_charges(
        self, *, since: str | None = None, until: str | None = None
    ) -> dict[str, tuple[int, Money]]:
        """Gross document counts and values, including same-day cancellations."""
        start, end = self._window(since, until)
        return {
            row["kind"]: (row["documents"], self._money(row["amount"]))
            for row in self._queries.close_charges(since=start, until=end)
        }

    def book_by_site(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        as_of: datetime | None = None,
    ) -> list[BookSiteRow]:
        """The money book site by site: owed today, given up and recovered in a window.

        The three figures answer different questions and are kept apart here exactly as they
        are on the account book. Owed is a position today; written off and recovered are
        movements over the window. A site that only appears on the movement side still prints,
        because a site the shop gave up on and never billed again is a real line.
        """
        until = cap_window(until, as_of, self.clock.zone)
        start, end = self._window(since, until)
        as_of = report_cutoff_before(until, self.clock.zone) or as_of
        owed = {(row.customer_code, row.site_code): row for row in self.aging_by_site(as_of=as_of)}
        given_up = {
            (row.customer_code, row.site_code): row
            for row in self.written_off_by_site(since=start, until=end)
        }
        back = {
            (row.customer_code, row.site_code): row
            for row in self.recoveries_by_site(since=start, until=end)
        }
        keys = sorted(set(owed) | set(given_up) | set(back))
        return [
            BookSiteRow(
                customer_code=key[0],
                site_code=key[1],
                site_name=(
                    owed[key].site_name
                    if key in owed
                    else given_up[key].site_name
                    if key in given_up
                    else back[key].site_name
                ),
                invoices=0 if key not in owed else owed[key].invoices,
                outstanding=self._money(0 if key not in owed else owed[key].total.minor),
                write_offs=0 if key not in given_up else given_up[key].write_offs,
                written_off=self._money(
                    0 if key not in given_up else given_up[key].written_off.minor
                ),
                recoveries=0 if key not in back else back[key].recoveries,
                recovered=self._money(0 if key not in back else back[key].recovered.minor),
            )
            for key in keys
        ]
