"""The stock and margin reports: what the shelf is worth and what the work earned.

Kept apart from the operational reports because these read money, not jobs: a shelf value, a
margin and a warranty exposure are figures an owner asks for by name, and they share the same
queries the money reports use.
"""

from __future__ import annotations

from cogwright.domain.report_types import (
    ClassMarginRow,
    CustomerParts,
    MarginRow,
    PartsMonth,
    PartsPeriod,
    SiteParts,
)
from cogwright.domain.reports_base import ReportBase
from cogwright.domain.reports_labour import LabourReports
from cogwright.domain.reports_money_helpers import period_label
from cogwright.domain.reports_shelf import ShelfReports


class StockReports(LabourReports, ShelfReports, ReportBase):
    """What the shelf holds and what the work on it earned."""

    def parts_margin(self, *, days: int = 30) -> list[MarginRow]:
        return [
            MarginRow(
                sku=str(row["sku"]),
                name=str(row["name"]),
                quantity=int(row["quantity"]),
                revenue=self._money(row["revenue_minor"]),
                cost=self._money(row["cost_minor"]),
                margin=self._money(row["margin_minor"]),
            )
            for row in self._queries.parts_margin(since=self._since(days))
        ]

    def parts_margin_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[PartsPeriod]:
        """Parts fitted added up into calendar quarters, newest first.

        A quarter is its months added up, never a second reading of the shelf, so the quarter
        and the months behind it cannot disagree about the same parts.
        """
        return self._roll_up_parts(self.parts_margin_by_month(since=since, until=until), "quarter")

    def parts_margin_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[PartsPeriod]:
        """Parts fitted added up into calendar years, newest first."""
        return self._roll_up_parts(self.parts_margin_by_month(since=since, until=until), "year")

    def _roll_up_parts(self, months: list[PartsMonth], span: str) -> list[PartsPeriod]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[PartsMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            PartsPeriod(
                period=period,
                lines=sum(row.lines for row in rows),
                quantity=sum(row.quantity for row in rows),
                revenue=self._money(sum(row.revenue.minor for row in rows)),
                cost=self._money(sum(row.cost.minor for row in rows)),
                margin=self._money(sum(row.margin.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def parts_margin_by_site(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[SiteParts]:
        """Parts fitted per site, the biggest consumer of the shelf first.

        Read beside the per-account view, this says whether one address is taking the shelf
        or the whole account is.
        """
        start, end = self._window(since, until)
        return [
            SiteParts(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                lines=int(row["lines"] or 0),
                quantity=int(row["quantity"] or 0),
                revenue=self._money(row["revenue_minor"]),
                cost=self._money(row["cost_minor"]),
                margin=self._money(row["margin_minor"]),
            )
            for row in self._queries.parts_margin_by_site(since=start, until=end)
        ]

    def parts_margin_by_customer(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[CustomerParts]:
        """Parts fitted per account, the biggest consumer of the shelf first.

        A shop that stocks for one account's fleet wants to know that account is the one
        taking the parts, and a shop with a dozen small accounts wants to know none of them is
        getting the shelf at cost. The margin is the true margin, because every part carries
        its cost on the line.
        """
        start, end = self._window(since, until)
        return [
            CustomerParts(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                lines=int(row["lines"] or 0),
                quantity=int(row["quantity"] or 0),
                revenue=self._money(row["revenue_minor"]),
                cost=self._money(row["cost_minor"]),
                margin=self._money(row["margin_minor"]),
            )
            for row in self._queries.parts_margin_by_customer(since=start, until=end)
        ]

    def parts_margin_by_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[PartsMonth]:
        """Parts fitted month by month, newest first, with the margin on each month.

        A shop asking whether this month beat last month wants one line per month, and the
        parts are the half of the work it can actually measure a margin on, because labour has
        no cost rate behind it.
        """
        start, end = self._window(since, until)
        return [
            PartsMonth(
                month=str(row["month"]),
                lines=int(row["lines"] or 0),
                quantity=int(row["quantity"] or 0),
                revenue=self._money(row["revenue_minor"]),
                cost=self._money(row["cost_minor"]),
                margin=self._money(row["margin_minor"]),
            )
            for row in self._queries.parts_margin_by_month(since=start, until=end)
        ]

    def margin_by_class(
        self, *, days: int = 30, since: str | None = None, until: str | None = None
    ) -> list[ClassMarginRow]:
        """The same parts margin, added up by the class the shelf files each part under.

        A manager deciding what to stock asks which kind of part pays for the shelf, and a
        list of a hundred SKUs does not answer that. The rows carry the same three money
        figures as the per-part report, so the two can be read side by side.
        """
        start, end = self._window(since, until)
        if start is None and end is None:
            start = self._since(days)
        return [
            ClassMarginRow(
                part_class=str(row["part_class"]),
                parts=int(row["parts"]),
                quantity=int(row["quantity"]),
                revenue=self._money(row["revenue_minor"]),
                cost=self._money(row["cost_minor"]),
                margin=self._money(row["margin_minor"]),
            )
            for row in self._queries.margin_by_class(since=start, until=end)
        ]


__all__ = ["StockReports"]
