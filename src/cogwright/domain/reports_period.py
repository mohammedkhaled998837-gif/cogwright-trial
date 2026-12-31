"""The period reads: what a month, a quarter or a site was worth.

A period is the close added up, and the same figure is read three ways - by month, by quarter and
by site - which have to agree. They sit together here so that agreement is easy to keep, apart
from the book reads that answer whose money it is.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from cogwright.domain.report_money_types_close import CloseMonth, ClosePeriod, CloseSite
from cogwright.domain.reports_money_helpers import period_label


class PeriodReports:
    """A period's worth, grouped by month, by quarter and by site."""

    #: Supplied by the report object that composes this mixin.
    _queries: Any
    _money: Callable[..., Any]
    revenue_by_month: Callable[..., Any]
    revenue_by_site: Callable[..., Any]
    cash_by_month: Callable[..., Any]
    refunds_by_month: Callable[..., Any]
    write_offs_by_month: Callable[..., Any]
    recoveries_by_month: Callable[..., Any]
    tax_by_month: Callable[..., Any]
    collections_by_month: Callable[..., Any]
    cash_by_site: Callable[..., Any]
    refunds_by_site: Callable[..., Any]
    written_off_by_site: Callable[..., Any]
    recoveries_by_site: Callable[..., Any]

    def close_by_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[CloseMonth]:
        """The period close month by month, newest first.

        Each side is read from the month report that owns it and joined on the month, so a
        month that only has a refund in it, or only a recovery, still prints a line: a month
        where money went back and nothing was billed is a real month to close. Months are
        never summed into one figure, because a shop closes one month at a time.
        """
        months: dict[str, CloseMonth] = {}

        def slot(month: str) -> CloseMonth:
            existing = months.get(month)
            if existing is not None:
                return existing
            empty = CloseMonth(
                month=month,
                bills=0,
                invoiced=self._money(0),
                received=self._money(0),
                refunds=0,
                refunded=self._money(0),
                write_offs=0,
                written_off=self._money(0),
                recoveries=0,
                recovered=self._money(0),
            )
            months[month] = empty
            return empty

        for revenue in self.revenue_by_month(since=since, until=until):
            current = slot(revenue.month)
            months[revenue.month] = CloseMonth(
                month=revenue.month,
                bills=revenue.invoices,
                invoiced=revenue.invoiced,
                received=current.received,
                refunds=current.refunds,
                refunded=current.refunded,
                write_offs=current.write_offs,
                written_off=current.written_off,
                recoveries=current.recoveries,
                recovered=current.recovered,
            )
        for cash in self.cash_by_month(since=since, until=until):
            current = slot(cash.month)
            months[cash.month] = CloseMonth(
                month=cash.month,
                bills=current.bills,
                invoiced=current.invoiced,
                received=cash.received,
                refunds=current.refunds,
                refunded=current.refunded,
                write_offs=current.write_offs,
                written_off=current.written_off,
                recoveries=current.recoveries,
                recovered=current.recovered,
            )
        for refund in self.refunds_by_month(since=since, until=until):
            current = slot(refund.month)
            months[refund.month] = CloseMonth(
                month=refund.month,
                bills=current.bills,
                invoiced=current.invoiced,
                received=current.received,
                refunds=refund.refunds,
                refunded=refund.refunded,
                write_offs=current.write_offs,
                written_off=current.written_off,
                recoveries=current.recoveries,
                recovered=current.recovered,
            )
        for given_up in self.write_offs_by_month(since=since, until=until):
            current = slot(given_up.month)
            months[given_up.month] = CloseMonth(
                month=given_up.month,
                bills=current.bills,
                invoiced=current.invoiced,
                received=current.received,
                refunds=current.refunds,
                refunded=current.refunded,
                write_offs=given_up.write_offs,
                written_off=given_up.written_off,
                recoveries=current.recoveries,
                recovered=current.recovered,
            )
        for back in self.recoveries_by_month(since=since, until=until):
            current = slot(back.month)
            months[back.month] = CloseMonth(
                month=back.month,
                bills=current.bills,
                invoiced=current.invoiced,
                received=current.received,
                refunds=current.refunds,
                refunded=current.refunded,
                write_offs=current.write_offs,
                written_off=current.written_off,
                recoveries=back.recoveries,
                recovered=back.recovered,
            )
        return [months[month] for month in sorted(months, reverse=True)]

    def close_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[ClosePeriod]:
        """The period close added up into calendar quarters, newest first.

        A quarter is its three months added up, never a second reading of the book, so the
        quarter close and the month close can never disagree about the same stretch. A quarter
        with nothing in it is absent rather than printed as a row of zeroes.
        """
        return self._roll_up_close(self.close_by_month(since=since, until=until), "quarter")

    def close_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[ClosePeriod]:
        """The period close added up into calendar years, newest first.

        The year is the months added up, the same way a quarter is, so the year-end figures and
        the months behind them cannot disagree.
        """
        return self._roll_up_close(self.close_by_month(since=since, until=until), "year")

    def _roll_up_close(self, months: list[CloseMonth], span: str) -> list[ClosePeriod]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[CloseMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            ClosePeriod(
                period=period,
                bills=sum(row.bills for row in rows),
                invoiced=self._money(sum(row.invoiced.minor for row in rows)),
                received=self._money(sum(row.received.minor for row in rows)),
                refunds=sum(row.refunds for row in rows),
                refunded=self._money(sum(row.refunded.minor for row in rows)),
                write_offs=sum(row.write_offs for row in rows),
                written_off=self._money(sum(row.written_off.minor for row in rows)),
                recoveries=sum(row.recoveries for row in rows),
                recovered=self._money(sum(row.recovered.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def close_by_site(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[CloseSite]:
        """The period close site by site, the biggest earner first.

        Every side is read from the report that owns it over the same closed window, so the
        sites add up to the one-screen close and cannot disagree with it. A site that only saw
        a refund still prints, because that site still has to be closed.
        """
        billed = {
            (row.customer_code, row.site_code): row
            for row in self.revenue_by_site(days=None, since=since, until=until)
        }
        taken: dict[tuple[str, str], int] = {}
        names: dict[tuple[str, str], str] = {}
        for payment in self.cash_by_site(since=since, until=until):
            place = (payment.customer_code, payment.site_code)
            taken[place] = taken.get(place, 0) + payment.received.minor
            names[place] = payment.site_name
        back = {
            (row.customer_code, row.site_code): row
            for row in self.refunds_by_site(since=since, until=until)
        }
        given_up = {
            (row.customer_code, row.site_code): row
            for row in self.written_off_by_site(since=since, until=until)
        }
        recovered = {
            (row.customer_code, row.site_code): row
            for row in self.recoveries_by_site(since=since, until=until)
        }
        keys = sorted(set(billed) | set(taken) | set(back) | set(given_up) | set(recovered))
        built: list[CloseSite] = []
        for key in keys:
            invoice = billed.get(key)
            name = (
                invoice.site_name
                if invoice is not None
                else back[key].site_name
                if key in back
                else given_up[key].site_name
                if key in given_up
                else recovered[key].site_name
                if key in recovered
                else names[key]
            )
            built.append(
                CloseSite(
                    customer_code=key[0],
                    site_code=key[1],
                    site_name=name,
                    bills=0 if invoice is None else invoice.invoices,
                    invoiced=self._money(0 if invoice is None else invoice.invoiced.minor),
                    received=self._money(taken.get(key, 0)),
                    refunded=self._money(0 if key not in back else back[key].refunded.minor),
                    written_off=self._money(
                        0 if key not in given_up else given_up[key].written_off.minor
                    ),
                    recovered=self._money(
                        0 if key not in recovered else recovered[key].recovered.minor
                    ),
                )
            )
        return sorted(
            built, key=lambda row: (-row.invoiced.minor, row.customer_code, row.site_code)
        )
