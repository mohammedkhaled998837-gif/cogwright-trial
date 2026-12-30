"""The tax reports: what was collected on the bills and what was given back on the notes.

Tax is a movement like cash, but it never reaches the shop's account: it is collected for the tax
office and paid on, so it is read on the bill's issue date and never on the day the money moved.
"""

from __future__ import annotations

from cogwright.domain.report_money_types_close import TaxCustomer, TaxPeriod, TaxSite
from cogwright.domain.reports_base import ReportBase
from cogwright.domain.reports_money_helpers import period_label


class TaxReports(ReportBase):
    """Tax charged, tax credited back, and the periods they are paid over."""

    def tax_periods(
        self,
        *,
        since: str | None = None,
        until: str | None = None,
        quarter: bool = False,
        year: bool = False,
    ) -> list[TaxPeriod]:
        """Tax charged and credited per month, or added up into quarters or years.

        A quarter or a year is the month rows summed, so the views cannot disagree about the
        same period: the months are the only place the figures are read from the book.
        """
        start, end = self._window(since, until)
        months = [
            TaxPeriod(
                period=str(row["month"]),
                invoices=int(row["invoices"]),
                charged=self._money(row["invoiced_minor"]),
                notes=int(row["notes"]),
                credited=self._money(row["credited_minor"]),
            )
            for row in self._queries.tax_by_month(since=start, until=end)
        ]
        if not quarter and not year:
            return months
        span = "year" if year else "quarter"
        grouped: dict[str, list[TaxPeriod]] = {}
        for row in months:
            grouped.setdefault(period_label(row.period, span), []).append(row)
        return [
            TaxPeriod(
                period=period,
                invoices=sum(row.invoices for row in rows),
                charged=self._money(sum(row.charged.minor for row in rows)),
                notes=sum(row.notes for row in rows),
                credited=self._money(sum(row.credited.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def tax_by_site(self, *, since: str | None = None, until: str | None = None) -> list[TaxSite]:
        """Tax charged and credited per site, biggest net charge first.

        An account with three addresses under two tax rules wants the address, not the
        account: the filing is per jurisdiction, and the site is the closest thing the book
        has to one.
        """
        start, end = self._window(since, until)
        return [
            TaxSite(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                invoices=int(row["invoices"]),
                charged=self._money(row["invoiced_minor"]),
                notes=int(row["notes"]),
                credited=self._money(row["credited_minor"]),
            )
            for row in self._queries.tax_by_site(since=start, until=end)
        ]

    def tax_by_customer(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[TaxCustomer]:
        """Tax charged and credited per account, biggest net charge first.

        The month report answers what has to be filed; this answers what a customer was
        charged, which is the question that arrives as a phone call.
        """
        start, end = self._window(since, until)
        return [
            TaxCustomer(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                invoices=int(row["invoices"]),
                charged=self._money(row["invoiced_minor"]),
                notes=int(row["notes"]),
                credited=self._money(row["credited_minor"]),
            )
            for row in self._queries.tax_by_customer(since=start, until=end)
        ]


__all__ = ["TaxReports"]
