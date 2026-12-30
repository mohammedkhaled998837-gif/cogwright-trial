"""The stock count repository, in its own module."""

from __future__ import annotations

from cogwright.store import catalogue, stock_counts


def test_the_catalogue_still_offers_the_stock_count_repository() -> None:
    """Everything that imported it from the parts store keeps working."""
    assert catalogue.StockCountRepository is stock_counts.StockCountRepository
    assert "StockCountRepository" in catalogue.__all__


def test_the_parts_store_keeps_the_part_repository() -> None:
    """The parts and their rates stayed; only the count moved."""
    assert hasattr(catalogue, "PartRepository")
    assert hasattr(catalogue, "LabourRateRepository")
    assert not hasattr(stock_counts, "PartRepository")
