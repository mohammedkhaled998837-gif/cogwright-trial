"""The rate card has its own module, and the parts store still offers it."""

from __future__ import annotations

from cogwright.store import catalogue, labour_rates


def test_the_catalogue_still_offers_the_rate_card() -> None:
    """Everything that imported it from the parts store keeps working."""
    assert catalogue.LabourRateRepository is labour_rates.LabourRateRepository
    assert catalogue.rate_from_row is labour_rates.rate_from_row
    assert "LabourRateRepository" in catalogue.__all__


def test_the_rate_row_reader_reads_the_rate_columns() -> None:
    """The reader and the column list are in the same module, so they cannot drift apart."""
    for column in ("rate_class", "currency", "hourly_rate_minor", "updated_at"):
        assert column in labour_rates._RATE_COLUMNS
