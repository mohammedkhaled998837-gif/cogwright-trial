"""The quotation repository, in its own module."""

from __future__ import annotations

from cogwright.store import billing, quotations


def test_the_billing_module_still_offers_the_quotation_repository() -> None:
    """Everything that imported it from the billing store keeps working."""
    assert billing.QuotationRepository is quotations.QuotationRepository
    assert "QuotationRepository" in billing.__all__


def test_the_quotation_columns_are_the_row_the_repository_reads() -> None:
    """One column list, so a read cannot come back with a different shape than a write."""
    for column in ("work_order_id", "revision", "state", "total_minor", "expires_at"):
        assert column in quotations._QUOTATION_COLUMNS
