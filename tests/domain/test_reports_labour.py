"""The labour and shelf reports, apart from the stock report that composes them."""

from __future__ import annotations

from cogwright.domain.reports_labour import LabourReports
from cogwright.domain.reports_shelf import ShelfReports
from cogwright.domain.reports_stock import StockReports


def test_the_stock_report_carries_labour_and_the_shelf() -> None:
    """The composed report still answers every read it did before the move."""
    assert issubclass(StockReports, LabourReports)
    assert issubclass(StockReports, ShelfReports)
    for name in (
        "labour_revenue",
        "labour_by_month",
        "stock",
        "stock_by_class",
        "warranty_exposure",
    ):
        assert hasattr(StockReports, name)


def test_hours_and_the_shelf_stay_in_their_own_modules() -> None:
    """Hours are a movement over a window; a shelf figure is a position today."""
    assert not hasattr(LabourReports, "stock")
    assert not hasattr(ShelfReports, "labour_revenue")
