"""What the work was worth: revenue, margin, tax and the warranty the shop absorbed."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from cogwright.domain.report_quality_types import DefectWarranty
from cogwright.domain.report_types import (
    CustomerMargin,
    JobMarginRow,
    MarginMonth,
    ModelWarranty,
    RevenueRow,
    SiteMargin,
    SiteRevenue,
    SiteWarranty,
    WarrantyMonth,
    WarrantyPeriod,
)
from cogwright.domain.reports_money_helpers import period_label
from cogwright.specs.errors import ValidationError
from cogwright.specs.money import Money


class ValueReports:
    """What the work was worth: revenue, margin, tax and the warranty the shop absorbed."""

    #: Supplied by the report service this is mixed into.
    _queries: Any
    currency: str
    warranty_exposure: Any
    _since: Callable[..., str]
    _money: Callable[[int | None], Money]
    _window: Callable[..., tuple[Any, Any]]

    def warranty_by_defect(self, *, days: int = 365) -> list[DefectWarranty]:
        """What each fault code cost the shop in absorbed work, the worst code first.

        The account board says who keeps claiming; this says what keeps failing, which is
        the difference between a customer relationship and a machine that should not have
        been sold.
        """
        return [
            DefectWarranty(
                defect_code=str(row["defect_code"]),
                quotations=int(row["quotations"]),
                covered=Money(int(row["covered_minor"]), self.currency),
            )
            for row in self._queries.warranty_by_defect(since=self._since(days))
        ]

    def warranty_by_quarter(self, *, days: int = 365) -> list[WarrantyPeriod]:
        """Covered work added up into calendar quarters, newest first.

        A quarter is its months added up, so the quarter and the months behind it cannot
        disagree about what the shop absorbed.
        """
        return self._roll_up_warranty(self.warranty_exposure(days=days), "quarter")

    def warranty_by_year(self, *, days: int = 3650) -> list[WarrantyPeriod]:
        """Covered work added up into calendar years, newest first."""
        return self._roll_up_warranty(self.warranty_exposure(days=days), "year")

    def _roll_up_warranty(self, months: list[WarrantyMonth], span: str) -> list[WarrantyPeriod]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[WarrantyMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            WarrantyPeriod(
                period=period,
                quotations=sum(row.quotations for row in rows),
                covered=self._money(sum(row.covered.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def warranty_by_model(self, *, days: int = 365) -> list[ModelWarranty]:
        """Covered work per machine model, the most expensive model first.

        The site that keeps claiming is worth a look at the plant; the model that keeps
        claiming is worth a conversation with the maker, and it is the only view that can
        start one.
        """
        if days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        return [
            ModelWarranty(
                manufacturer=str(row["manufacturer"]),
                model_code=str(row["model_code"]),
                quotations=int(row["quotations"]),
                covered=self._money(row["covered_minor"]),
            )
            for row in self._queries.warranty_by_model(since=self._since(days))
        ]

    def warranty_by_site(self, *, days: int = 365) -> list[SiteWarranty]:
        """Covered work per site, the most expensive site first.

        The account that keeps claiming is worth a conversation; the address that keeps
        claiming is worth a look at the machine. The quotations counted are the ones with
        something covered on them.
        """
        if days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        return [
            SiteWarranty(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                quotations=int(row["quotations"]),
                covered=self._money(row["covered_minor"]),
            )
            for row in self._queries.warranty_by_site(since=self._since(days))
        ]

    def tax_collected(self, *, days: int = 90) -> tuple[Money, Money, Money]:
        """Tax charged on the bills issued in the window, and what was credited off them.

        Both sides are anchored to the invoice's issue date, not to when the credit note
        was written. A bill from last quarter credited today would otherwise count its
        credit in this window and not its charge, and "tax invoiced less tax credited"
        came out negative for a shop that had charged nothing in the period.
        """
        row = self._queries.tax_collected(since=self._since(days))
        invoiced = self._money(0 if row is None else row["invoiced_minor"])
        credited = self._money(0 if row is None else row["credited_minor"])
        return invoiced, credited, Money(invoiced.minor - credited.minor, invoiced.currency)

    def job_margin_by_site(self, *, days: int = 90) -> list[SiteMargin]:
        """The margin per site, the biggest parts earner first.

        Labour is kept out of the margin, exactly as it is on the job and month views, because
        the shop holds no technician cost rate to subtract.
        """
        if days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        return [
            SiteMargin(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                jobs=int(row["jobs"] or 0),
                labour=self._money(row["labour_minor"]),
                parts=self._money(row["parts_minor"]),
                parts_cost=self._money(row["parts_cost_minor"]),
            )
            for row in self._queries.job_margin_by_site(since=self._since(days))
        ]

    def job_margin_by_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[MarginMonth]:
        """The margin month by month, newest first, grouped by the month the job was opened.

        A shop comparing this month with last wants one line per month rather than a list of
        jobs, and the month is the month the work was taken in: that is when the hours and the
        parts were committed, whatever month the bill went out in.
        """
        start, end = self._window(since, until)
        return [
            MarginMonth(
                month=str(row["month"]),
                jobs=int(row["jobs"] or 0),
                labour=self._money(row["labour_minor"]),
                parts=self._money(row["parts_minor"]),
                parts_cost=self._money(row["parts_cost_minor"]),
            )
            for row in self._queries.job_margin_by_month(since=start, until=end)
        ]

    def job_margin_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[MarginMonth]:
        """The margin added up into calendar quarters, newest first."""
        return self._roll_up_margin(self.job_margin_by_month(since=since, until=until), "quarter")

    def job_margin_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[MarginMonth]:
        """The margin added up into calendar years, newest first.

        The year is the months added up, the same way a quarter is, so the annual figure and
        the months behind it cannot disagree.
        """
        return self._roll_up_margin(self.job_margin_by_month(since=since, until=until), "year")

    def _roll_up_margin(self, months: list[MarginMonth], span: str) -> list[MarginMonth]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[MarginMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            MarginMonth(
                month=period,
                jobs=sum(row.jobs for row in rows),
                labour=self._money(sum(row.labour.minor for row in rows)),
                parts=self._money(sum(row.parts.minor for row in rows)),
                parts_cost=self._money(sum(row.parts_cost.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def job_margin_by_customer(self, *, days: int = 90) -> list[CustomerMargin]:
        """The job margin added up per account, the account that earned most first.

        The per-job report answers "did this job pay"; this answers "which account does",
        which is the question a manager with a van and two fitters actually has.
        """
        return [
            CustomerMargin(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                jobs=int(row["jobs"]),
                labour=self._money(row["labour_minor"]),
                parts=self._money(row["parts_minor"]),
                parts_cost=self._money(row["parts_cost_minor"]),
            )
            for row in self._queries.job_margin_by_customer(since=self._since(days))
        ]

    def revenue_by_customer(
        self,
        *,
        days: int = 90,
        as_of: datetime | None = None,
        since: str | None = None,
        until: str | None = None,
    ) -> list[RevenueRow]:
        """Invoiced, paid and owed per customer, for the bills issued in the window.

        The window selects which invoices the row covers, by issue date. `paid` is
        everything paid against those invoices whenever it was paid, and `outstanding` is
        what is still owed on them now - so a bill issued inside the window and settled
        after it is a row with money paid on it, which is what an operator asking "what
        did this customer's work earn" wants. A payment is never counted twice: it belongs
        to the invoice it settled.
        """
        start, end = self._window(since, until)
        if start is None:
            start = self._since(days, as_of=as_of)
        return [
            RevenueRow(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                invoices=int(row["invoices"]),
                invoiced=self._money(row["invoiced_minor"]),
                paid=self._money(row["paid_minor"]),
                outstanding=self._money(row["outstanding_minor"]),
            )
            for row in self._queries.revenue_by_customer(since=start, until=end)
        ]

    def revenue_by_site(
        self,
        *,
        days: int = 90,
        as_of: datetime | None = None,
        since: str | None = None,
        until: str | None = None,
    ) -> list[SiteRevenue]:
        """Invoiced, paid and owed per site, for the bills issued in the window.

        The same window rule as the account report: the window picks the bills by issue date,
        paid and owed are those bills' current figures. The sites add up to the accounts,
        because every bill was written for a job and every job names a site.
        """
        start, end = self._window(since, until)
        if start is None:
            start = self._since(days, as_of=as_of)
        return [
            SiteRevenue(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                invoices=int(row["invoices"]),
                invoiced=self._money(row["invoiced_minor"]),
                paid=self._money(row["paid_minor"]),
                outstanding=self._money(row["outstanding_minor"]),
            )
            for row in self._queries.revenue_by_site(since=start, until=end)
        ]

    def job_margin(self, *, days: int = 90) -> list[JobMarginRow]:
        """Booked labour and parts per job opened inside the window, and the margin.

        A job with nothing booked against it is listed with zeros rather than hidden: it
        is a job that has earned nothing yet, which is worth seeing. The money is what was
        booked to the job, not what was invoiced - `revenue_by_customer` answers the second
        question, and confusing the two is how a shop thinks it has earned money it has not
        billed.
        """
        rows = self._queries.job_margin(since=self._since(days))
        return [
            JobMarginRow(
                number=str(row["number"]),
                state=str(row["state"]),
                customer_code=str(row["customer_code"]),
                labour=self._money(row["labour_minor"]),
                parts=self._money(row["parts_minor"]),
                parts_cost=self._money(row["parts_cost_minor"]),
            )
            for row in rows
        ]
