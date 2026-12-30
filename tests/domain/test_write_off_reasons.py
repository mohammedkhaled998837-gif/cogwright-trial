"""The write-offs by reason: what the shop stopped collecting, and why."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.domain.reports import ReportService
from cogwright.specs.clock import FixedClock
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def reports(database: Database, clock: FixedClock) -> ReportService:
    return ReportService(database, clock, "USD")


def test_a_write_off_is_counted_under_the_reason_it_was_given(
    shop: Workshop, reports: ReportService
) -> None:
    """The reason is what the shop typed when it gave up, and the report reads it back."""
    invoice = shop.billing.invoice(shop.released(), actor="ops")
    shop.billing.write_off(
        invoice.number, actor="manager", reason="customer gone", amount=Money(1000, "USD")
    )

    reasons = reports.write_off_reasons()

    assert [row.reason for row in reasons] == ["customer gone"]
    assert reasons[0].write_offs == 1
    assert reasons[0].written_off == Money(1000, "USD")


def test_nothing_written_off_reads_as_no_reasons(reports: ReportService) -> None:
    """A shop that has given up on nothing gets no rows, not a zero row per reason."""
    assert reports.write_off_reasons() == []
