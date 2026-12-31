"""What is out with customers: quotations still open and bills past their due date."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from cogwright.domain.report_money_types_close import QuoteMonth, QuotePeriod
from cogwright.domain.report_types import (
    CustomerQuotes,
    OverdueRow,
    QuotationRow,
    SiteQuotes,
)
from cogwright.domain.reports_money_helpers import period_label
from cogwright.specs.clock import day_of, start_of_day, to_iso
from cogwright.specs.errors import ValidationError
from cogwright.specs.money import Money


class QuoteReports:
    """What is out with customers: quotations still open and bills past their due date."""

    #: Supplied by the report service this is mixed into.
    _queries: Any
    currency: str
    clock: Any
    _since: Callable[..., str]
    _money: Callable[[int | None], Money]
    _window: Callable[..., tuple[Any, Any]]

    def open_quotations(
        self, *, days: int | None = None, since: str | None = None, until: str | None = None
    ) -> list[QuotationRow]:
        """Quotations awaiting a decision, soonest expiry first.

        Without a window every open quotation is listed; with one, only those that lapse
        inside it. A quotation with no expiry date is open but never urgent, so a window
        does not hide it.
        """
        self._window(since, until)
        if days is not None and days < 0:
            raise ValidationError("days must not be negative", days=days)
        # The horizon is the end of the last shop day in the window, not a number of hours from
        # now: a quotation good until today is still open this evening, and a window that ended
        # at the hour it was raised would hide the one offer somebody can still accept.
        horizon = (
            None
            if days is None
            else to_iso(
                start_of_day(self.clock.today() + timedelta(days=days + 1), self.clock.zone)
            )
        )
        rows = self._queries.open_quotations(horizon=horizon, since=since, until=until)
        return [
            QuotationRow(
                work_order=str(row["work_order"]),
                revision=int(row["revision"]),
                state=str(row["state"]),
                customer_code=str(row["customer_code"]),
                total=self._money(row["total_minor"]),
                expires_at=str(row["expires_at"] or ""),
            )
            for row in rows
        ]

    def quotations_by_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[QuoteMonth]:
        """Quotations raised each month, and how much of what was priced came back.

        Pricing, replacement, acceptance and refusal each count on their own day.
        A new revision reverses the quoted value of the one it replaces.
        """
        start, end = self._window(since, until)
        return [
            QuoteMonth(
                month=str(row["month"]),
                quotations=int(row["quotations"] or 0),
                quoted=self._money(row["quoted_minor"]),
                accepted=int(row["accepted"] or 0),
                won=self._money(row["won_minor"]),
                declined=int(row["declined"] or 0),
            )
            for row in self._queries.quotations_by_month(since=start, until=end)
        ]

    def quotations_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[QuotePeriod]:
        """Pricing added up into calendar quarters, newest first, with the quarter's win rate.

        The rate is recomputed from the quarter's own counts rather than averaged from the
        months: a month with one quotation must not weigh as much as a month with thirty.
        """
        return self._roll_up_quotes(self.quotations_by_month(since=since, until=until), "quarter")

    def quotations_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[QuotePeriod]:
        """Pricing added up into calendar years, newest first, with the year's win rate."""
        return self._roll_up_quotes(self.quotations_by_month(since=since, until=until), "year")

    def _roll_up_quotes(self, months: list[QuoteMonth], span: str) -> list[QuotePeriod]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[QuoteMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            QuotePeriod(
                period=period,
                quotations=sum(row.quotations for row in rows),
                quoted=self._money(sum(row.quoted.minor for row in rows)),
                accepted=sum(row.accepted for row in rows),
                won=self._money(sum(row.won.minor for row in rows)),
                declined=sum(row.declined for row in rows),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def open_quotations_by_site(
        self, *, days: int | None = None, since: str | None = None, until: str | None = None
    ) -> list[SiteQuotes]:
        """The open quotations added up per site, the biggest decision first.

        The account view says who to ring; this says which address the decision is about, and
        carries the soonest expiry on that site's list so the call can name a date.
        """
        self._window(since, until)
        if days is not None and days < 0:
            raise ValidationError("days must not be negative", days=days)
        horizon = None if days is None else to_iso(self.clock.now() + timedelta(days=days))
        return [
            SiteQuotes(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                quotations=int(row["quotations"]),
                value=self._money(row["value_minor"]),
                soonest_expires_at=str(row["soonest_expires_at"]),
            )
            for row in self._queries.open_quotations_by_site(
                horizon=horizon, since=since, until=until
            )
        ]

    def open_quotations_by_customer(
        self, *, days: int | None = None, since: str | None = None, until: str | None = None
    ) -> list[CustomerQuotes]:
        """The open quotations added up per account, the biggest decision first.

        A shop chasing a decision rings accounts. The expiry carried is the soonest on that
        account's list, and an account whose quotes carry no expiry at all reads as the last
        day of the calendar rather than being hidden: open is open.
        """
        self._window(since, until)
        if days is not None and days < 0:
            raise ValidationError("days must not be negative", days=days)
        horizon = None if days is None else to_iso(self.clock.now() + timedelta(days=days))
        return [
            CustomerQuotes(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                quotations=int(row["quotations"]),
                value=self._money(row["value_minor"]),
                soonest_expires_at=""
                if str(row["soonest_expires_at"]).startswith("9999")
                else str(row["soonest_expires_at"]),
            )
            for row in self._queries.open_quotations_by_customer(
                horizon=horizon, since=since, until=until
            )
        ]

    def overdue_invoices(self, *, as_of: datetime | None = None) -> list[OverdueRow]:
        """Bills past their due date with money still owed, as of `as_of` or now."""
        today = to_iso(
            start_of_day(
                day_of(self.clock.now() if as_of is None else as_of, self.clock.zone),
                self.clock.zone,
            )
        )
        return [
            OverdueRow(
                number=str(row["number"]),
                due_at=str(row["due_at"]),
                due=self._money(row["due_minor"]),
            )
            for row in self._queries.overdue_invoices(
                today=today, moment=to_iso(as_of) if as_of else None
            )
        ]
