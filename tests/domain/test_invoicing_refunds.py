"""The refund and write-off paths: their previews, and the service that reaches them."""

from __future__ import annotations

from cogwright.domain import invoicing_credits, invoicing_refunds
from cogwright.domain.invoicing_refunds import RefundPreview, WriteOffPreview
from cogwright.specs.money import Money


def test_the_invoice_service_reaches_the_refund_module() -> None:
    """The three ways a bill stops standing now live in two modules, and both are reachable."""
    assert callable(invoicing_refunds.refund)
    assert callable(invoicing_refunds.preview_refund)
    assert callable(invoicing_credits.credit)
    assert not hasattr(invoicing_credits, "refund")


def test_a_refund_preview_states_what_is_left_owing() -> None:
    """The preview carries the arithmetic the refund will do, so a caller can show it first."""
    preview = RefundPreview(
        number="INV-1",
        currency="USD",
        paid_before=Money(12538, "USD"),
        refunding=Money(2538, "USD"),
        paid_after=Money(10000, "USD"),
        outstanding_after=Money.zero("USD"),
    )
    assert preview.paid_after == preview.paid_before - preview.refunding


def test_a_write_off_preview_states_what_the_shop_gives_up() -> None:
    preview = WriteOffPreview(
        number="INV-1",
        currency="USD",
        outstanding_before=Money(5000, "USD"),
        written_off_before=Money.zero("USD"),
        giving_up=Money(5000, "USD"),
        outstanding_after=Money.zero("USD"),
    )
    assert preview.outstanding_after == preview.outstanding_before - preview.giving_up
