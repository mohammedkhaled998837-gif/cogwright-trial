"""Credit limits: what an account may owe at once, and the invoice that is refused."""

from __future__ import annotations

import pytest
from tests.workshop import Workshop

from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import WorkOrderState
from cogwright.specs.errors import MoneyError, RuleViolationError
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


def _cap(shop: Workshop, amount: str) -> None:
    customer = shop.customers.by_code("ACME")
    shop.customers.set_credit_limit(customer.id, actor="manager", limit=Money.parse(amount, "USD"))


def _invoice_another_job(shop: Workshop, serial: str) -> str:
    """A whole second job on another unit of the same customer, billed and released."""
    unit = shop.equipment.register_unit(
        actor="ops",
        model_id=shop.unit.model_id,
        site_id=shop.unit.site_id,
        serial_number=serial,
        commissioned_at="2023-01-01T00:00:00.000Z",
        warranty_months=12,
    )
    order = shop.orders.open(actor="ops", unit_id=unit.id, reported_fault="noisy")
    shop.orders.record_finding(
        order.id,
        actor="tech",
        defect_code=shop.first_defect(),
        severity=shop.severity(),
        description="drive end bearing rough",
    )
    shop.orders.diagnose(order.id, actor="ops")
    shop.billing.book_labour(
        order.id,
        actor="tech",
        technician="tech.ahmed",
        rate_class=shop.rate_class(),
        hours=shop.one_hour(),
        performed_on="2026-03-03",
    )
    shop.billing.issue_quotation(order.id, actor="ops")
    shop.billing.accept_quotation(order.id, actor="ops")
    for state in (WorkOrderState.IN_PROGRESS, WorkOrderState.INSPECTION, WorkOrderState.RELEASED):
        shop.orders.transition(order.id, actor="ops", target=state)
    return shop.billing.invoice(order.id, actor="ops").number


def test_a_limit_is_stored_on_the_account_and_read_back(shop: Workshop) -> None:
    assert shop.customers.by_code("ACME").credit_limit is None
    _cap(shop, "200.00")
    customer = shop.customers.by_code("ACME")
    assert customer.credit_limit == Money(20000)
    assert customer.to_json()["credit_limit"] == {
        "minor": 20000,
        "currency": "USD",
        "rendered": "200.00",
    }


def test_setting_a_limit_is_audited(shop: Workshop) -> None:
    _cap(shop, "200.00")
    customer = shop.customers.by_code("ACME")
    trail = AuditTrail(shop.database, shop.clock)
    entries = trail.history(entity="customer", entity_id=customer.id)
    assert next(entry.action for entry in entries) == "customer.credit_limit"
    assert entries[0].payload["limit"] == "200.00"


def test_an_invoice_inside_the_limit_goes_out(shop: Workshop) -> None:
    _cap(shop, "500.00")
    order_id = shop.released()
    invoice = shop.billing.invoice(order_id, actor="ops")
    assert invoice.total == Money(12538)


def test_an_invoice_past_the_limit_is_refused(shop: Workshop) -> None:
    _cap(shop, "80.00")
    _invoice_another_job(shop, "SN-2")
    with pytest.raises(RuleViolationError, match="past its credit limit") as raised:
        _invoice_another_job(shop, "SN-3")
    assert raised.value.context == {
        "customer": "ACME",
        "limit": "80.00",
        "open_balance": "51.53",
        "invoice_total": "51.53",
    }


def test_a_payment_reopens_the_headroom(shop: Workshop) -> None:
    _cap(shop, "80.00")
    first = _invoice_another_job(shop, "SN-2")
    with pytest.raises(RuleViolationError, match="past its credit limit"):
        _invoice_another_job(shop, "SN-3")
    shop.billing.pay(first, actor="ops", amount=Money.parse("25.00", "USD"))
    # The refused attempt already registered its unit, so the retry is another one.
    assert _invoice_another_job(shop, "SN-4") == "INV-2026-00002"


def test_an_account_without_a_limit_is_never_capped(shop: Workshop) -> None:
    for serial in ("SN-2", "SN-3", "SN-4"):
        _invoice_another_job(shop, serial)


def test_removing_the_limit_removes_the_cap(shop: Workshop) -> None:
    _cap(shop, "200.00")
    _invoice_another_job(shop, "SN-2")
    customer = shop.customers.by_code("ACME")
    shop.customers.set_credit_limit(customer.id, actor="manager", limit=None)
    assert shop.customers.by_code("ACME").credit_limit is None
    assert _invoice_another_job(shop, "SN-3") == "INV-2026-00002"


def test_a_paid_invoice_stops_counting_against_the_limit(shop: Workshop) -> None:
    _cap(shop, "51.53")
    first = _invoice_another_job(shop, "SN-2")
    shop.billing.pay(first, actor="ops", amount=Money.parse("51.53", "USD"))
    assert _invoice_another_job(shop, "SN-3") == "INV-2026-00002"


def test_a_limit_in_another_currency_is_refused(shop: Workshop) -> None:
    customer = shop.customers.by_code("ACME")
    with pytest.raises(MoneyError, match="account's currency"):
        shop.customers.set_credit_limit(
            customer.id, actor="manager", limit=Money.parse("200.00", "EUR")
        )


def test_the_credit_book_can_be_read_in_bands(shop: Workshop, database: Database) -> None:
    """How many accounts are over, at, or near their limit, and how much sits in each band."""
    from cogwright.domain.reports import ReportService

    _cap(shop, "80.00")
    _invoice_another_job(shop, "SN-2")
    reports = ReportService(database, shop.clock, "USD")

    bands = reports.credit_bands()
    assert [row.band for row in bands] == ["over half"]
    assert bands[0].accounts == 1
    assert bands[0].limit == Money(8000)
    assert bands[0].open_balance == Money(5153)
    assert bands[0].headroom == Money(2847)
    assert reports.credit_positions()[0].used_share == 64.4


def test_an_account_at_its_limit_is_in_its_own_band(shop: Workshop, database: Database) -> None:
    """At the limit is not over it, and the bands are exclusive at the bottom."""
    from cogwright.domain.reports import ReportService

    _cap(shop, "51.53")
    _invoice_another_job(shop, "SN-2")
    reports = ReportService(database, shop.clock, "USD")

    bands = reports.credit_bands()
    assert [row.band for row in bands] == ["at limit"]
    assert bands[0].headroom == Money(0)


def test_a_band_holds_the_accounts_that_belong_to_it(shop: Workshop, database: Database) -> None:
    """Two accounts, two bands, and the bands add up to the credit report they came from."""
    from cogwright.domain.reports import ReportService

    _cap(shop, "80.00")
    _invoice_another_job(shop, "SN-2")
    second = shop.customers.create(actor="ops", code="BORE", name="Bore Co", currency="USD")
    shop.customers.set_credit_limit(second.id, actor="manager", limit=Money.parse("50.00", "USD"))
    reports = ReportService(database, shop.clock, "USD")

    bands = reports.credit_bands()
    positions = reports.credit_positions()
    assert [row.band for row in bands] == ["over half", "clear"]
    assert sum(row.accounts for row in bands) == len(positions)
    assert sum(row.open_balance.minor for row in bands) == sum(
        row.open_balance.minor for row in positions
    )
    assert sum(row.limit.minor for row in bands) == sum(row.limit.minor for row in positions)


def test_a_zero_limit_with_money_open_reads_as_full() -> None:
    """A closed limit is not an undefined one, and money open on it is the worst case."""
    from cogwright.domain.report_money_types import CreditPosition

    row = CreditPosition(
        customer_code="ACME",
        customer_name="Acme Water",
        limit=Money(0),
        open_balance=Money(500),
        open_invoices=1,
    )
    assert row.used_share == 100.0
    assert row.over_limit is True
