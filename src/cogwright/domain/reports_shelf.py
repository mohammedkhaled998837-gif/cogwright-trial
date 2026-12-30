"""The shelf reports: what is in stock, what it is worth and what the counts found.

A shelf figure is a position today, so these reads take no window and are grouped by class or by
part rather than by month. The variance reads sit here because a count is the only thing that
moves a shelf figure without a sale.
"""

from __future__ import annotations

from cogwright.domain.report_types import (
    ClassStockRow,
    ClassVariance,
    CountMonth,
    CustomerWarranty,
    StockCountRow,
    StockRow,
    WarrantyMonth,
)
from cogwright.domain.reports_base import ReportBase
from cogwright.domain.reports_money_helpers import period_label
from cogwright.specs.errors import ValidationError
from cogwright.specs.money import Money


class ShelfReports(ReportBase):
    """What the shelf holds, and the counts that corrected it."""

    # -- stock ------------------------------------------------------------
    def stock(self) -> list[StockRow]:
        return [
            StockRow(
                sku=str(row["sku"]),
                name=str(row["name"]),
                part_class=str(row["part_class"]),
                stock_on_hand=int(row["stock_on_hand"]),
                reorder_point=int(row["reorder_point"]),
                value=self._money(row["value_minor"]),
                below_reorder=bool(row["below_reorder"]),
            )
            for row in self._queries.stock_position()
        ]

    def stock_by_class(self) -> list[ClassStockRow]:
        """The shelf by class, biggest slice of cash first.

        The shop-wide shelf value is one figure; this says which classes that figure is made
        of, which is what a purchase order is decided from.
        """
        return [
            ClassStockRow(
                part_class=str(row["part_class"]),
                parts=int(row["parts"]),
                units=int(row["units"] or 0),
                value=self._money(row["value_minor"]),
                low_parts=int(row["low_parts"] or 0),
            )
            for row in self._queries.stock_by_class()
        ]

    def stock_counts(self, *, days: int = 90) -> list[StockCountRow]:
        """What physical counts found in the window, worst difference first."""
        rows = [
            StockCountRow(
                sku=str(row["sku"]),
                name=str(row["name"]),
                shelf_before=int(row["shelf_before"]),
                counted=int(row["counted"]),
                variance=int(row["variance"]),
                reason=str(row["reason"]),
                actor=str(row["actor"]),
                counted_at=str(row["counted_at"]),
            )
            for row in self._queries.stock_counts(since=self._since(days))
        ]
        return sorted(rows, key=lambda row: (-abs(row.variance), row.counted_at))

    def stock_counts_by_month(self, *, days: int = 90) -> list[CountMonth]:
        """Counts taken each month, newest first, with the differences they found.

        A month of counts that found nothing is a month the shelf was right, which is worth
        knowing; short and over are kept apart because four missing and three extra reads as
        one lost, and it is not.
        """
        if days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        return [
            CountMonth(
                month=str(row["month"]),
                counts=int(row["counts"] or 0),
                variances=int(row["variances"] or 0),
                short_units=int(row["short_units"] or 0),
                over_units=int(row["over_units"] or 0),
            )
            for row in self._queries.stock_counts_by_month(since=self._since(days))
        ]

    def stock_counts_by_quarter(self, *, days: int = 365) -> list[CountMonth]:
        """Counts taken added up into calendar quarters, newest first.

        A quarter is its months summed, so the quarter and the months behind it cannot
        disagree about how much the shelf was out.
        """
        return self._roll_up_counts(self.stock_counts_by_month(days=days), "quarter")

    def stock_counts_by_year(self, *, days: int = 3650) -> list[CountMonth]:
        """Counts taken added up into calendar years, newest first."""
        return self._roll_up_counts(self.stock_counts_by_month(days=days), "year")

    def _roll_up_counts(self, months: list[CountMonth], span: str) -> list[CountMonth]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[CountMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            CountMonth(
                month=period,
                counts=sum(row.counts for row in rows),
                variances=sum(row.variances for row in rows),
                short_units=sum(row.short_units for row in rows),
                over_units=sum(row.over_units for row in rows),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def stock_count_variances(self, *, days: int = 90) -> list[ClassVariance]:
        """What the counts found, by part class, the class that lost most units first.

        `units_lost` is the net difference, so a class that lost four and gained three reads
        as one lost; the short and over columns are there because that is a different story
        from four missing, and the net alone cannot tell them apart.
        """
        return [
            ClassVariance(
                part_class=str(row["part_class"]),
                counts=int(row["counts"]),
                variances=int(row["variances"] or 0),
                units_lost=int(row["units_lost"] or 0),
                short=int(row["short"] or 0),
                over=int(row["over"] or 0),
            )
            for row in self._queries.stock_count_variances(since=self._since(days))
        ]

    def stock_value(self) -> Money:
        row = self._queries.stock_value()
        return self._money(0 if row is None else row["value_minor"])

    def warranty_by_customer(self, *, days: int = 365) -> list[CustomerWarranty]:
        """Covered work per account, the account that claimed most first.

        The month report says what warranty cost the shop; this says whose equipment it was,
        which is the fact a service agreement is renegotiated on.
        """
        return [
            CustomerWarranty(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                quotations=int(row["quotations"]),
                covered=self._money(row["covered_minor"]),
            )
            for row in self._queries.warranty_by_customer(since=self._since(days))
        ]

    # -- money ------------------------------------------------------------
    def warranty_exposure(self, *, days: int = 365) -> list[WarrantyMonth]:
        return [
            WarrantyMonth(
                month=str(row["month"]),
                quotations=int(row["quotations"]),
                covered=self._money(row["covered_minor"]),
            )
            for row in self._queries.warranty_exposure(since=self._since(days))
        ]
