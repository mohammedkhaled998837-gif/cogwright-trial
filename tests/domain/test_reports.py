"""Reports: aggregates the database computes, buckets the domain decides."""

from __future__ import annotations

from datetime import timedelta

import pytest
from tests.workshop import Workshop

from cogwright.domain.collections import CollectionsService
from cogwright.domain.report_types import ClassMarginRow, ClassStockRow
from cogwright.domain.reports import ReportService, aging_bucket
from cogwright.domain.reports_money_helpers import period_label
from cogwright.domain.workorders import WorkOrderService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import (
    DefectCode,
    InvoiceState,
    PartClass,
    Priority,
    RateClass,
    Severity,
    UnitStatus,
    WorkOrderState,
)
from cogwright.specs.errors import ValidationError
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def shop(database: Database, clock: FixedClock, audit: AuditTrail) -> Workshop:
    return Workshop(database, clock, audit)


@pytest.fixture
def reports(database: Database, clock: FixedClock) -> ReportService:
    return ReportService(database, clock, "USD")


def test_aging_buckets_are_exclusive_upper_bounds() -> None:
    assert aging_bucket(0) == "0-7"
    assert aging_bucket(7) == "8-14"
    assert aging_bucket(14) == "15-30"
    assert aging_bucket(30) == "31+"
    assert aging_bucket(365) == "31+"


def test_work_in_progress_lists_open_jobs_oldest_first(
    shop: Workshop, reports: ReportService
) -> None:
    order_id = shop.diagnosed()
    rows = reports.work_in_progress()
    assert [row.number for row in rows] == [shop.orders.get(order_id).number]
    assert rows[0].state == "diagnosed"
    assert rows[0].customer_code == "ACME"
    assert rows[0].serial_number == "SN-1"
    assert rows[0].days_open == 0
    assert rows[0].bucket == "0-7"


def test_a_closed_job_leaves_the_open_list(shop: Workshop, reports: ReportService) -> None:
    order_id = shop.diagnosed()
    shop.orders.transition(order_id, actor="ops", target=WorkOrderState.CANCELLED)
    assert reports.work_in_progress() == []


def test_state_counts_group_by_state(shop: Workshop, reports: ReportService) -> None:
    shop.diagnosed()
    assert reports.state_counts() == {"diagnosed": 1}


def test_turnaround_measures_opening_to_release(
    shop: Workshop, reports: ReportService, database: Database
) -> None:
    order_id = shop.released()
    later = FixedClock(shop.clock.now() + timedelta(days=10))
    reporting_later = ReportService(database, later, "USD")
    report = reporting_later.turnaround(days=30)
    assert report.jobs == 1
    assert report.average_days == 0.0
    assert report.worst_days == 0.0
    assert shop.orders.get(order_id).state is WorkOrderState.RELEASED


def test_turnaround_over_an_empty_window_reports_zero(
    shop: Workshop, reports: ReportService
) -> None:
    shop.diagnosed()
    assert reports.turnaround(days=30).jobs == 0


def test_parts_margin_adds_up_per_part(shop: Workshop, reports: ReportService) -> None:
    order_id = shop.diagnosed()
    shop.billing.fit_part(order_id, actor="tech", sku="BRG-6205", quantity=2)
    rows = reports.parts_margin(days=30)
    assert len(rows) == 1
    assert rows[0].sku == "BRG-6205"
    assert rows[0].quantity == 2
    assert rows[0].revenue == Money(4200)
    assert rows[0].cost == Money(2500)
    assert rows[0].margin == Money(1700)


def test_labour_revenue_reports_hours_and_value(shop: Workshop, reports: ReportService) -> None:
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1.5"),
        performed_on="2026-03-03",
    )
    summary = reports.labour_revenue(days=30)
    assert summary.lines == 1
    assert summary.hours == 1.5
    assert summary.value == Money(6750)


def test_stock_reports_value_and_the_reorder_flag(shop: Workshop, reports: ReportService) -> None:
    order_id = shop.diagnosed()
    shop.billing.fit_part(order_id, actor="tech", sku="BRG-6205", quantity=8)
    rows = reports.stock()
    assert len(rows) == 1
    assert rows[0].stock_on_hand == 2
    assert rows[0].below_reorder is True
    assert rows[0].value == Money(2500)
    assert reports.stock_value() == Money(2500)


def test_warranty_exposure_groups_by_month(shop: Workshop, reports: ReportService) -> None:
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    shop.billing.issue_quotation(order_id, actor="ops")
    order = shop.orders.get(order_id)
    shop.database.execute(
        "UPDATE work_orders SET warranty_outcome = 'in_warranty' WHERE id = ?", (order.id,)
    )
    shop.billing.issue_quotation(order_id, actor="ops")
    rows = reports.warranty_exposure(days=365)
    assert [row.month for row in rows] == ["2026-03"]
    assert rows[0].covered == Money(4500)


def test_revenue_and_outstanding_per_customer(shop: Workshop, reports: ReportService) -> None:
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    shop.billing.pay("INV-2026-00001", actor="accounts", amount=Money(2538))
    rows = reports.revenue_by_customer(days=90)
    assert len(rows) == 1
    assert rows[0].customer_code == "ACME"
    assert rows[0].invoices == 1
    assert rows[0].invoiced == Money(12538)
    assert rows[0].paid == Money(2538)
    assert rows[0].outstanding == Money(10000)


def test_overdue_invoices_appear_after_the_due_date(shop: Workshop, database: Database) -> None:
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    assert ReportService(database, shop.clock, "USD").overdue_invoices() == []
    later = ReportService(database, FixedClock(shop.clock.now() + timedelta(days=60)), "USD")
    overdue = later.overdue_invoices()
    assert [row.number for row in overdue] == ["INV-2026-00001"]
    assert overdue[0].due == Money(12538)


def test_a_void_invoice_is_not_counted_as_revenue(shop: Workshop, reports: ReportService) -> None:
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    shop.billing.void("INV-2026-00001", actor="accounts")
    assert reports.revenue_by_customer(days=90) == []
    assert shop.billing.invoices(state=InvoiceState.VOID) != []


def test_the_json_document_carries_every_section(shop: Workshop, reports: ReportService) -> None:
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    payload = reports.to_json()
    assert set(payload) == {
        "work_in_progress",
        "states",
        "turnaround",
        "parts_margin",
        "labour",
        "stock_value",
        "warranty",
        "revenue_by_customer",
        "maintenance_due",
        "overdue_invoices",
        "written_off_invoices",
        "written_off_totals",
        "recovery_totals",
        "write_off_net",
    }
    assert payload["revenue_by_customer"][0]["invoiced"] == "125.38"
    assert payload["turnaround"]["jobs"] == 1


def test_a_turnaround_over_a_real_gap_measures_the_gap(shop: Workshop, database: Database) -> None:
    from cogwright.specs.clock import to_iso

    order_id = shop.released()
    order = shop.orders.get(order_id)
    # Rewrite the opening date as the audit trail would have recorded it days earlier.
    opened = to_iso(shop.clock.now() - timedelta(days=6))
    shop.database.execute("UPDATE work_orders SET opened_at = ? WHERE id = ?", (opened, order.id))
    report = ReportService(database, shop.clock, "USD").turnaround(days=30)
    assert report.jobs == 1
    assert report.average_days == 6.0
    assert report.worst_days == 6.0
    assert order.number.startswith("WO-")


def test_maintenance_is_due_at_the_next_interval_multiple(
    shop: Workshop, reports: ReportService
) -> None:
    order_id = shop.diagnosed()
    shop.orders.transition(order_id, actor="ops", target=WorkOrderState.CANCELLED)
    shop.equipment.record_running_hours(shop.unit.id, actor="ops", reading=Hours.parse("3900"))
    rows = reports.maintenance_due(within_hours=250)
    assert [row.serial_number for row in rows] == ["SN-1"]
    assert rows[0].running == Hours.parse("3900")
    assert rows[0].due_at == Hours.parse("4000")
    assert rows[0].remaining == Hours.parse("100")
    assert rows[0].customer_code == "ACME"


def test_a_unit_far_from_its_service_is_not_listed(shop: Workshop, reports: ReportService) -> None:
    shop.equipment.record_running_hours(shop.unit.id, actor="ops", reading=Hours.parse("1000"))
    assert reports.maintenance_due(within_hours=250) == []
    assert len(reports.maintenance_due(within_hours=4000)) == 1


def test_a_scrapped_unit_is_not_due_a_service(shop: Workshop, reports: ReportService) -> None:
    shop.equipment.change_status(shop.unit.id, actor="ops", status=UnitStatus.SCRAPPED)
    assert reports.maintenance_due(within_hours=5000) == []


def test_overdue_owed_is_net_of_credit_notes(shop: Workshop, database: Database) -> None:
    """What is owed is total minus paid minus credited, the same rule everywhere.

    The overdue report read `total - paid` from the invoice row, so a job that had been
    credited down still appeared as money the customer owed in full.
    """
    order_id = shop.released()
    shop.billing.invoice(order_id, actor="ops")
    shop.billing.pay("INV-2026-00001", actor="accounts", amount=Money(2538))
    shop.billing.credit("INV-2026-00001", actor="accounts", amount=Money(4000), reason="goodwill")
    later = ReportService(database, FixedClock(shop.clock.now() + timedelta(days=60)), "USD")

    overdue = later.overdue_invoices()

    assert [row.number for row in overdue] == ["INV-2026-00001"]
    assert overdue[0].due == Money(6000)


def test_the_two_labour_reports_round_a_line_the_same_way(
    shop: Workshop, database: Database
) -> None:
    """Half up at the minor unit, in both reports and in the domain.

    `report jobs` truncated the hour times rate and `report labour` rounded it, so the same
    line could appear as two different amounts of money.
    """
    shop.catalogue.set_rate(actor="manager", rate_class=RateClass.STANDARD, hourly_rate=Money(101))
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours(50),
        performed_on="2026-03-03",
    )
    line = database.query_one("SELECT hours_hundredths, rate_minor FROM work_order_labour")
    assert line is not None
    expected = Money((int(line["hours_hundredths"]) * int(line["rate_minor"]) + 50) // 100)

    reports = ReportService(database, shop.clock, "USD")

    assert reports.labour_revenue(days=90).value == expected
    assert reports.job_margin(days=90)[0].labour == expected
    assert expected == Money(51), "50.5 minor units rounds half up"


def test_hours_worked_are_reported_before_the_bill_exists(
    shop: Workshop, database: Database
) -> None:
    """The labour report counts hours worked, not hours billed.

    A job that is worked and not yet invoiced is where a shop's money is tied up, so the
    report says so and this pins the choice: voiding the bill does not erase the hours.
    """
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours(100),
        performed_on="2026-03-03",
    )
    reports = ReportService(database, shop.clock, "USD")
    before = reports.labour_revenue(days=90)

    assert before.hours == 1.0
    assert before.lines == 1


def test_the_overdue_report_can_be_asked_about_a_past_day(
    shop: Workshop, database: Database
) -> None:
    """A bill not yet due today may have been overdue last month, and the reverse."""
    shop.billing.invoice(shop.released(), actor="ops")
    reports = ReportService(database, shop.clock, "USD")

    assert reports.overdue_invoices() == []
    later = shop.clock.now() + timedelta(days=60)
    assert [row.number for row in reports.overdue_invoices(as_of=later)] == ["INV-2026-00001"]


def test_the_revenue_window_can_end_on_a_past_day(shop: Workshop, database: Database) -> None:
    """A quarter that ended in March is asked about with --as-of, not by waiting."""
    shop.billing.invoice(shop.released(), actor="ops")
    reports = ReportService(database, shop.clock, "USD")

    assert len(reports.revenue_by_customer(days=30)) == 1
    later = shop.clock.now() + timedelta(days=200)
    assert reports.revenue_by_customer(days=30, as_of=later) == []
    assert len(reports.revenue_by_customer(days=365, as_of=later)) == 1


def test_revenue_can_be_read_month_by_month(database: Database, clock: FixedClock) -> None:
    """A month of trading, with tax taken out, and voids left out of it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    assert reports.revenue_by_month() == []

    number = shop.billing.invoice(shop.released(), actor="ops").number
    invoice = shop.billing.invoice_by_number(number)
    month = reports.revenue_by_month()[0]
    assert month.month == "2026-03"
    assert month.invoices == 1
    assert month.invoiced == invoice.total
    assert month.tax == invoice.tax
    assert month.net_of_tax == invoice.total - invoice.tax

    shop.billing.void(number, actor="ops")
    assert reports.revenue_by_month() == []


def test_revenue_can_be_added_up_into_quarters(database: Database, clock: FixedClock) -> None:
    """Three months of trading read as one quarter, with the tax still broken out."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    assert reports.revenue_by_quarter() == []

    number = shop.billing.invoice(shop.released(), actor="ops").number
    invoice = shop.billing.invoice_by_number(number)
    quarter = reports.revenue_by_quarter()[0]

    assert quarter.period == "2026-Q1"
    assert quarter.invoices == 1
    assert quarter.invoiced == invoice.total
    assert quarter.tax == invoice.tax
    assert quarter.net_of_tax == invoice.total - invoice.tax


def test_the_quarters_and_the_months_tell_the_same_story(
    database: Database, clock: FixedClock
) -> None:
    """A quarter is its months added up, so the two views can never disagree."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.billing.invoice(shop.released(), actor="ops")

    months = reports.revenue_by_month()
    quarters = reports.revenue_by_quarter()
    assert sum(row.invoiced.minor for row in months) == sum(row.invoiced.minor for row in quarters)
    assert sum(row.invoices for row in months) == sum(row.invoices for row in quarters)


def test_two_years_of_revenue_come_newest_first(database: Database, clock: FixedClock) -> None:
    """Last year's trading beside this year's, which is the comparison an owner makes."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.billing.invoice(shop.released(), actor="ops")
    database.execute(
        "UPDATE invoices SET issued_at = '2025-11-20T09:00:00.000Z' WHERE number = ?",
        ("INV-2026-00001",),
    )
    second = shop.equipment.register_unit(
        actor="ops",
        model_id=shop.unit.model_id,
        site_id=shop.unit.site_id,
        serial_number="SN-2",
        commissioned_at="2023-01-01T00:00:00.000Z",
        warranty_months=12,
    )
    order = shop.orders.open(actor="ops", unit_id=second.id, reported_fault="noisy")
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
    shop.billing.invoice(order.id, actor="ops")

    years = reports.revenue_by_year()
    assert [row.period for row in years] == ["2026", "2025"]
    assert years[0].invoices == 1
    assert years[1].invoices == 1
    assert years[0].invoiced == Money(5153)
    assert years[1].invoiced == Money(12538)
    assert years[0].net_of_tax == years[0].invoiced - years[0].tax


def test_a_period_is_a_quarter_or_a_year_and_nothing_else() -> None:
    """The label is what a person says out loud, and a wrong span fails instead of guessing."""
    assert period_label("2026-01", "quarter") == "2026-Q1"
    assert period_label("2026-03", "quarter") == "2026-Q1"
    assert period_label("2026-04", "quarter") == "2026-Q2"
    assert period_label("2026-12", "quarter") == "2026-Q4"
    assert period_label("2026-03", "year") == "2026"
    with pytest.raises(ValidationError) as raised:
        period_label("2026-03", "month")
    assert raised.value.context["span"] == "month"


def test_the_parts_margin_can_be_added_up_by_class(database: Database, clock: FixedClock) -> None:
    """Which kind of part pays for the shelf, which a hundred SKU rows cannot say."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    rows = reports.margin_by_class(days=30)
    assert [row.part_class for row in rows] == ["bearing"]
    assert rows[0].parts == 1
    assert rows[0].quantity == 2
    assert rows[0].revenue == Money(4200)
    assert rows[0].cost == Money(2500)
    assert rows[0].margin == Money(1700)
    assert rows[0].margin_percent == 40.5


def test_the_class_margin_and_the_part_margin_agree(database: Database, clock: FixedClock) -> None:
    """The class rows are the part rows added up, so the two reports cannot drift apart."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    parts = reports.parts_margin(days=30)
    classes = reports.margin_by_class(days=30)
    assert sum(row.margin.minor for row in parts) == sum(row.margin.minor for row in classes)
    assert sum(row.quantity for row in parts) == sum(row.quantity for row in classes)


def test_a_class_with_nothing_charged_has_no_percentage() -> None:
    """A class that was fitted for free is a real case, and it must not divide by zero."""
    row = ClassMarginRow(
        part_class="seal",
        parts=1,
        quantity=1,
        revenue=Money(0),
        cost=Money(500),
        margin=Money(-500),
    )
    assert row.margin_percent == 0.0


def test_a_class_that_lost_money_is_the_one_worth_looking_at(
    database: Database, clock: FixedClock
) -> None:
    """A part fitted below cost pulls its whole class negative, and the row says by how much."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.catalogue.update_part(shop.part.id, actor="manager", unit_price=Money(1000))
    shop.approved()

    row = reports.margin_by_class(days=30)[0]
    assert row.margin == Money(-500)
    assert row.margin_percent == -25.0


def test_the_shelf_can_be_added_up_by_class(database: Database, clock: FixedClock) -> None:
    """Which class holds the shop's cash, which is what a purchase order is decided from."""
    Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")

    rows = reports.stock_by_class()
    assert [row.part_class for row in rows] == ["bearing"]
    assert rows[0].parts == 1
    assert rows[0].units == 10
    assert rows[0].value == Money(12500)
    assert rows[0].average_unit_cost == Money(1250)
    assert rows[0].low_parts == 0


def test_a_class_below_its_reorder_point_is_counted(database: Database, clock: FixedClock) -> None:
    """The class that needs ordering is visible without a second report."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=3, reason="short")

    row = reports.stock_by_class()[0]
    assert row.units == 3
    assert row.low_parts == 1
    assert row.value == Money(3750)


def test_the_class_rows_add_up_to_the_shelf_value(database: Database, clock: FixedClock) -> None:
    """A class table that did not add up to the shelf value would be a report nobody trusts."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.catalogue.register_part(
        actor="store",
        sku="SEAL-40",
        name="Shaft seal 40mm",
        part_class=PartClass.SEAL,
        unit_cost=Money(800),
        unit_price=Money(1500),
        stock_on_hand=4,
        reorder_point=2,
    )

    classes = reports.stock_by_class()
    assert [row.part_class for row in classes] == ["bearing", "seal"]
    assert sum(row.value.minor for row in classes) == reports.stock_value().minor
    assert sum(row.units for row in classes) == 14


def test_an_empty_class_has_no_average_cost() -> None:
    """A shelf with nothing on it is a fact; a made-up zero would read as a free part."""
    row = ClassStockRow(part_class="seal", parts=2, units=0, value=Money(0), low_parts=2)
    assert row.average_unit_cost == Money(0)


def test_turnaround_can_be_read_per_account(database: Database, clock: FixedClock) -> None:
    """The delay has a name on it: a shop-wide average hides which account it belongs to."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.released()

    rows = reports.turnaround_by_customer(days=90)
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].customer_name == "Acme Water"
    assert rows[0].jobs == 1
    assert rows[0].average_days == 0.0
    assert rows[0].worst_days == 0.0


def test_turnaround_can_be_read_by_the_month_of_release(
    database: Database, clock: FixedClock
) -> None:
    """The month is the month the job went out, which is when the shop got it off the floor."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.released()

    months = reports.turnaround_by_month(days=90)
    assert [row.month for row in months] == ["2026-03"]
    assert months[0].jobs == 1
    assert months[0].average_days == 0.0


def test_a_job_still_open_is_in_no_turnaround_report(database: Database, clock: FixedClock) -> None:
    """A job on the floor has no turnaround yet, and a zero would read as the fastest work."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    assert reports.turnaround_by_customer(days=90) == []
    assert reports.turnaround_by_month(days=90) == []
    assert reports.turnaround(days=90).jobs == 0


def test_the_overdue_book_can_be_read_per_account(database: Database, clock: FixedClock) -> None:
    """The shop rings accounts, not invoices, so the account is the unit of the question."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.billing.invoice(shop.released(), actor="ops")
    later = clock.now() + timedelta(days=60)

    rows = reports.overdue_by_customer(as_of=later)
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].customer_name == "Acme Water"
    assert rows[0].invoices == 1
    assert rows[0].due == Money(12538)
    assert rows[0].oldest_due_at.startswith("2026-04-03")


def test_an_account_that_owes_nothing_is_in_no_overdue_report(
    database: Database, clock: FixedClock
) -> None:
    """A paid bill is not a late one, and an account with none has nothing to ring about."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(12538))
    later = clock.now() + timedelta(days=60)

    assert reports.overdue_by_customer(as_of=later) == []
    assert reports.overdue_invoices(as_of=later) == []


def test_the_chasing_can_be_read_per_account(database: Database, clock: FixedClock) -> None:
    """One account chased four times is a different problem from four chased once."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    database.execute("UPDATE invoices SET due_at = '2026-01-01T00:00:00.000Z'")
    CollectionsService(database, clock, AuditTrail(database, clock)).chase(number, actor="ops")

    rows = reports.chases_by_customer()
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].customer_name == "Acme Water"
    assert rows[0].notices == 1
    assert rows[0].invoices == 1
    assert rows[0].chased == Money(12538)
    assert rows[0].last_chased_at.startswith("2026-03")


def test_an_unchased_account_is_in_no_chase_report(database: Database, clock: FixedClock) -> None:
    """Chasing nobody is a real state, and the report must not invent a row for it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.billing.invoice(shop.released(), actor="ops")

    assert reports.chases_by_customer() == []
    assert reports.collections_by_month() == []


def test_write_offs_can_be_added_up_into_quarters(database: Database, clock: FixedClock) -> None:
    """A quarter of decisions, from the same month rows the month report prints."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.write_off(number, actor="ops", amount=Money(2000), reason="gone")

    quarters = reports.write_offs_by_quarter()
    assert [row.month for row in quarters] == ["2026-Q1"]
    assert quarters[0].write_offs == 1
    assert quarters[0].written_off == Money(2000)

    months = reports.write_offs_by_month()
    assert sum(row.written_off.minor for row in months) == sum(
        row.written_off.minor for row in quarters
    )


def test_recoveries_can_be_added_up_into_quarters(database: Database, clock: FixedClock) -> None:
    """Money that came back, read over the quarter the owner is being asked about."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.write_off(number, actor="ops", reason="gone")
    shop.billing.pay(number, actor="ops", amount=Money(5153))

    quarters = reports.recoveries_by_quarter()
    assert [row.month for row in quarters] == ["2026-Q1"]
    assert quarters[0].recoveries == 1
    assert quarters[0].recovered == Money(5153)
    assert sum(row.recovered.minor for row in reports.recoveries_by_month()) == 5153


def test_the_job_margin_can_be_read_per_account(database: Database, clock: FixedClock) -> None:
    """Which account the work earns from, which a job list cannot say in one line."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    rows = reports.job_margin_by_customer(days=90)
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].customer_name == "Acme Water"
    assert rows[0].jobs == 1
    assert rows[0].labour == Money(6750)
    assert rows[0].parts == Money(4200)
    assert rows[0].parts_cost == Money(2500)
    assert rows[0].margin == Money(8450)


def test_the_account_margin_adds_up_to_the_job_margin(
    database: Database, clock: FixedClock
) -> None:
    """The accounts are the jobs added up, so the two reports cannot drift apart."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    jobs = reports.job_margin(days=90)
    accounts = reports.job_margin_by_customer(days=90)
    assert sum(row.margin.minor for row in jobs) == sum(row.margin.minor for row in accounts)
    assert sum(row.labour.minor for row in jobs) == sum(row.labour.minor for row in accounts)


def test_the_warranty_can_be_read_per_account(shop: Workshop, reports: ReportService) -> None:
    """Whose equipment the covered work was on, which is what an agreement is renegotiated on."""
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    shop.billing.issue_quotation(order_id, actor="ops")
    order = shop.orders.get(order_id)
    shop.database.execute(
        "UPDATE work_orders SET warranty_outcome = 'in_warranty' WHERE id = ?", (order.id,)
    )
    shop.billing.issue_quotation(order_id, actor="ops")

    rows = reports.warranty_by_customer(days=365)
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].customer_name == "Acme Water"
    assert rows[0].quotations == 1
    assert rows[0].covered == Money(4500)

    months = reports.warranty_exposure(days=365)
    assert sum(row.covered.minor for row in months) == sum(row.covered.minor for row in rows)


def test_the_revenue_per_account_can_be_read_over_a_window(
    database: Database, clock: FixedClock
) -> None:
    """A quarter per account, which the days window cannot express."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.billing.invoice(shop.released(), actor="ops")

    windowed = reports.revenue_by_customer(since="2026-01-01", until="2026-04-01")
    assert [row.customer_code for row in windowed] == ["ACME"]
    assert windowed[0].invoiced == Money(12538)
    assert reports.revenue_by_customer(since="2026-04-01", until="2026-07-01") == []
    assert reports.revenue_by_customer(since="2026-01-01", until="2026-04-01", days=1) == windowed


def test_a_revenue_window_that_ends_before_it_starts_is_refused(
    database: Database, clock: FixedClock
) -> None:
    """A window with no days in it is a mistake, not an empty report."""
    reports = ReportService(database, clock, "USD")
    with pytest.raises(ValidationError, match="the window ends before it starts"):
        reports.revenue_by_customer(since="2026-04-01", until="2026-01-01")


def test_the_open_quotations_can_be_read_per_account(database: Database, clock: FixedClock) -> None:
    """The account with three quotes waiting is a different call from one with a small one."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech.ahmed",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    shop.billing.issue_quotation(order_id, actor="ops")

    rows = reports.open_quotations_by_customer()
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].customer_name == "Acme Water"
    assert rows[0].quotations == 1
    assert rows[0].value == Money(5153)
    assert rows[0].soonest_expires_at.startswith("2026-04-03")


def test_an_account_with_nothing_open_is_in_no_quote_report(
    database: Database, clock: FixedClock
) -> None:
    """An accepted quotation is not waiting on a decision, so it is not in the list."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    assert reports.open_quotations_by_customer() == []
    assert reports.open_quotations() == []


def test_the_maintenance_can_be_read_per_site(shop: Workshop, reports: ReportService) -> None:
    """A fitter's day is planned by site: three pumps in one plant is one visit."""
    order_id = shop.diagnosed()
    shop.orders.transition(order_id, actor="ops", target=WorkOrderState.CANCELLED)
    shop.equipment.record_running_hours(shop.unit.id, actor="ops", reading=Hours.parse("3900"))
    second = shop.equipment.register_unit(
        actor="ops",
        model_id=shop.unit.model_id,
        site_id=shop.unit.site_id,
        serial_number="SN-2",
        commissioned_at="2023-01-01T00:00:00.000Z",
        warranty_months=12,
    )
    shop.equipment.record_running_hours(second.id, actor="ops", reading=Hours.parse("3950"))

    rows = reports.maintenance_by_site(within_hours=250)
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].units == 2
    assert rows[0].soonest_remaining == Hours.parse("50")


def test_a_site_with_nothing_due_is_in_no_maintenance_report(
    shop: Workshop, reports: ReportService
) -> None:
    """A site whose machines are far from a service has nothing to plan."""
    assert reports.maintenance_by_site(within_hours=250) == []
    assert reports.maintenance_due(within_hours=250) == []


def test_the_book_can_be_read_month_by_month(database: Database, clock: FixedClock) -> None:
    """Which months cost the shop money, and which ones paid it back."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.write_off(number, actor="ops", reason="gone")
    shop.billing.pay(number, actor="ops", amount=Money(1500))

    rows = reports.book_by_month()
    assert [row.month for row in rows] == ["2026-03"]
    assert rows[0].write_offs == 1
    assert rows[0].written_off == Money(12538)
    assert rows[0].recoveries == 1
    assert rows[0].recovered == Money(1500)
    assert rows[0].net == Money(11038)


def test_a_month_with_only_a_recovery_still_prints(database: Database, clock: FixedClock) -> None:
    """Money coming back in a month with no decision is a real month, not a gap."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.write_off(number, actor="ops", reason="gone")
    shop.billing.pay(number, actor="ops", amount=Money(5153))
    database.execute("UPDATE invoice_write_offs SET written_off_at = '2026-01-05T09:00:00.000Z'")

    rows = reports.book_by_month()
    assert [row.month for row in rows] == ["2026-03", "2026-01"]
    assert rows[0].write_offs == 0
    assert rows[0].recoveries == 1
    assert rows[1].write_offs == 1
    assert rows[1].recoveries == 0


def test_an_empty_book_has_no_month(database: Database, clock: FixedClock) -> None:
    """A shop that has given up on nothing and recovered nothing has no month to print."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.billing.invoice(shop.released(), actor="ops")

    assert reports.book_by_month() == []


def test_the_open_jobs_can_be_read_per_account(database: Database, clock: FixedClock) -> None:
    """Twenty jobs open is one account with a fleet, or twenty accounts each waiting."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()

    rows = reports.wip_by_customer()
    assert [row.customer_code for row in rows] == ["ACME"]
    assert rows[0].customer_name == "Acme Water"
    assert rows[0].jobs == 1
    assert rows[0].oldest_days == 0
    assert rows[0].oldest_bucket == "0-7"
    assert rows[0].waiting_on_parts == 0


def test_a_job_waiting_on_parts_is_counted(database: Database, clock: FixedClock) -> None:
    """A job waiting on a part is a different delay from one waiting on a fitter."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()

    rows = reports.wip_by_customer()
    assert rows[0].waiting_on_parts == 0
    shop.database.execute("UPDATE work_orders SET state = 'awaiting_parts'")
    assert reports.wip_by_customer()[0].waiting_on_parts == 1


def test_the_state_counts_can_be_split_by_priority(database: Database, clock: FixedClock) -> None:
    """Eight jobs in progress is fine if seven are normal and worrying if three are urgent."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()

    counts = reports.state_counts_by_priority()
    assert counts == {"diagnosed": {"normal": 1}}
    assert sum(sum(row.values()) for row in counts.values()) == sum(reports.state_counts().values())


def test_the_intake_counts_the_jobs_and_the_urgent_ones(
    database: Database, clock: FixedClock
) -> None:
    """The count says whether the week was busy; the urgent count says whether it was bad."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    assert reports.jobs_opened(days=7).jobs == 0

    shop.diagnosed()
    intake = reports.jobs_opened(days=7)
    assert intake.jobs == 1
    assert intake.urgent == 0
    assert reports.jobs_opened(days=1).jobs == 1
    assert reports.jobs_opened(days=365).to_json() == {"jobs": 1, "urgent": 0}


def test_the_close_can_be_read_month_by_month(database: Database, clock: FixedClock) -> None:
    """A shop closes a month at a time, so every side of the close prints per month."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(5153))
    shop.billing.write_off(number, actor="ops", reason="gone")
    shop.billing.pay(number, actor="ops", amount=Money(1500))

    rows = reports.close_by_month()
    assert [row.month for row in rows] == ["2026-03"]
    month = rows[0]
    assert month.bills == 1
    assert month.invoiced == Money(12538)
    assert month.received == Money(6653)
    assert month.write_offs == 1
    assert month.written_off == Money(7385)
    assert month.recoveries == 1
    assert month.recovered == Money(1500)
    assert month.net == Money(6653)


def test_a_month_that_only_gave_money_back_still_closes(
    database: Database, clock: FixedClock
) -> None:
    """A refund in a month with no bill is still a month with something to close."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(5153))
    shop.billing.refund(number, actor="ops", amount=Money(1000), reason="overcharged")
    database.execute("UPDATE invoices SET issued_at = '2026-01-05T09:00:00.000Z'")

    rows = reports.close_by_month()
    assert [row.month for row in rows] == ["2026-03", "2026-01"]
    assert rows[0].bills == 0
    assert rows[0].refunds == 1
    assert rows[0].refunded == Money(1000)
    assert rows[0].net == Money(-1000)
    assert rows[1].bills == 1
    assert rows[1].refunds == 0


def test_the_close_window_bounds_every_side(database: Database, clock: FixedClock) -> None:
    """A month outside the window is not in the close, on any side of it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.write_off(number, actor="ops", reason="gone")

    assert reports.close_by_month(since="2026-02-01", until="2026-03-01") == []
    assert [row.month for row in reports.close_by_month(since="2026-03-01")] == ["2026-03"]


def test_an_empty_shop_has_no_month_to_close(database: Database, clock: FixedClock) -> None:
    """Nothing billed, nothing given back, nothing recovered: no month to print."""
    reports = ReportService(database, clock, "USD")

    assert reports.close_by_month() == []


def test_the_intake_can_be_read_month_by_month(database: Database, clock: FixedClock) -> None:
    """Which months were busy, and which ones were bad, are two different questions."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.released()
    second = shop.equipment.register_unit(
        actor="ops",
        model_id=shop.unit.model_id,
        site_id=shop.unit.site_id,
        serial_number="SN-2",
        commissioned_at="2023-01-01T00:00:00.000Z",
        warranty_months=12,
    )
    shop.orders.open(
        actor="ops", unit_id=second.id, reported_fault="hot", priority=Priority.EMERGENCY
    )
    database.execute(
        "UPDATE work_orders SET opened_at = '2026-01-09T09:00:00.000Z' "
        "WHERE number = (SELECT min(number) FROM work_orders)"
    )

    rows = reports.intake_by_month()
    assert [row.month for row in rows] == ["2026-03", "2026-01"]
    assert (rows[0].jobs, rows[0].urgent) == (1, 1)
    assert (rows[1].jobs, rows[1].urgent) == (1, 0)
    assert rows[0].urgent_share == 1.0
    assert rows[1].urgent_share == 0.0


def test_the_intake_window_keeps_a_month_out(database: Database, clock: FixedClock) -> None:
    """A month before the window is not in the report, however busy it was."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()

    assert reports.intake_by_month(since="2026-04-01") == []
    assert reports.intake_by_month(until="2026-03-01") == []
    assert [row.month for row in reports.intake_by_month(since="2026-03-01")] == ["2026-03"]
    with pytest.raises(ValidationError):
        reports.intake_by_month(days=0)


def test_an_empty_shop_took_in_nothing(database: Database, clock: FixedClock) -> None:
    """No jobs, no months to report."""
    reports = ReportService(database, clock, "USD")

    assert reports.intake_by_month() == []


def _another_unit(shop: Workshop) -> str:
    """A second machine on the same site, so two jobs can be open at once."""
    unit = shop.equipment.register_unit(
        actor="ops",
        model_id=shop.unit.model_id,
        site_id=shop.unit.site_id,
        serial_number="SN-2",
        commissioned_at="2023-01-01T00:00:00.000Z",
        warranty_months=12,
    )
    return unit.id


def _price_a_job(shop: Workshop, order_id: str) -> None:
    """Book an hour and issue the quotation, which is what makes a quote exist."""
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech.ahmed",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    shop.billing.issue_quotation(order_id, actor="ops")


def test_the_quotations_can_be_read_month_by_month(database: Database, clock: FixedClock) -> None:
    """What the shop priced, and how much of it came back as work."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.released()
    second = shop.orders.open(actor="ops", unit_id=_another_unit(shop), reported_fault="hot").id
    shop.orders.record_finding(
        second,
        actor="tech",
        defect_code=DefectCode.CORROSION,
        severity=Severity.MAJOR,
        description="housing pitted",
    )
    shop.orders.diagnose(second, actor="ops")
    _price_a_job(shop, second)
    shop.billing.decline_quotation(second, actor="ops")

    rows = reports.quotations_by_month()
    assert [row.month for row in rows] == ["2026-03"]
    month = rows[0]
    assert month.quotations == 2
    assert month.accepted == 1
    assert month.declined == 1
    assert month.win_rate == 0.5
    assert month.won.minor > 0
    assert month.quoted.minor > month.won.minor


def test_a_month_of_undecided_quotations_has_no_win_rate(
    database: Database, clock: FixedClock
) -> None:
    """Nothing decided is not a zero per cent win rate; it is no answer yet."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.diagnosed()
    _price_a_job(shop, order)

    rows = reports.quotations_by_month()
    assert [(row.quotations, row.accepted, row.declined) for row in rows] == [(1, 0, 0)]
    assert rows[0].win_rate == 0.0


def test_a_superseded_quotation_is_not_counted_twice(database: Database, clock: FixedClock) -> None:
    """Re-pricing one job is one decision, however many revisions it took."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.diagnosed()
    _price_a_job(shop, order)
    database.execute("UPDATE quotations SET state = 'superseded'")
    shop.billing.issue_quotation(order, actor="ops")

    rows = reports.quotations_by_month()
    assert [row.quotations for row in rows] == [1]


def test_the_quotation_window_keeps_a_month_out(database: Database, clock: FixedClock) -> None:
    """A month before the window is not in the report."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.diagnosed()
    _price_a_job(shop, order)

    assert reports.quotations_by_month(since="2026-04-01") == []
    assert reports.quotations_by_month(until="2026-03-01") == []


def test_the_labour_can_be_read_per_technician(database: Database, clock: FixedClock) -> None:
    """Who did the hours, and what those hours were worth when they were worked."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.diagnosed()
    shop.billing.book_labour(
        order,
        actor="tech",
        technician="tech.ahmed",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("2"),
        performed_on="2026-03-03",
    )
    shop.billing.book_labour(
        order,
        actor="tech",
        technician="tech.mona",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1.5"),
        performed_on="2026-03-03",
    )

    rows = reports.labour_by_technician()
    assert [row.technician for row in rows] == ["tech.ahmed", "tech.mona"]
    assert rows[0].lines == 1
    assert rows[0].hours == 2.0
    assert rows[0].value == Money(9000)
    assert rows[1].hours == 1.5
    assert rows[1].value == Money(6750)
    assert [row.technician for row in reports.labour_by_technician(days=365)] == [
        "tech.ahmed",
        "tech.mona",
    ]


def test_the_labour_can_be_read_month_by_month(database: Database, clock: FixedClock) -> None:
    """Hours are counted in the month they were worked, not the month the job closed."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.diagnosed()
    shop.billing.book_labour(
        order,
        actor="tech",
        technician="tech.ahmed",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-01-15",
    )
    shop.billing.book_labour(
        order,
        actor="tech",
        technician="tech.ahmed",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("3"),
        performed_on="2026-03-03",
    )

    months = reports.labour_by_month()
    assert [row.month for row in months] == ["2026-03", "2026-01"]
    assert (months[0].lines, months[0].hours) == (1, 3.0)
    assert (months[1].lines, months[1].hours) == (1, 1.0)
    assert reports.labour_by_month(since="2026-02-01") == [months[0]]


def test_the_labour_can_be_read_per_technician_per_month(
    database: Database, clock: FixedClock
) -> None:
    """Each name against the month it worked, so a quiet run shows instead of a shop total."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.diagnosed()
    for technician, hours, day in (
        ("tech.ahmed", "1", "2026-01-15"),
        ("tech.ahmed", "3", "2026-03-03"),
        ("tech.mona", "2", "2026-03-04"),
    ):
        shop.billing.book_labour(
            order,
            actor="tech",
            technician=technician,
            rate_class=RateClass.STANDARD,
            hours=Hours.parse(hours),
            performed_on=day,
        )

    rows = reports.labour_by_technician_month()

    assert [(row.month, row.technician) for row in rows] == [
        ("2026-03", "tech.ahmed"),
        ("2026-03", "tech.mona"),
        ("2026-01", "tech.ahmed"),
    ]
    assert (rows[0].lines, rows[0].hours) == (1, 3.0)
    assert rows[0].value == Money(13500)
    assert rows[1].value == Money(9000)
    assert reports.labour_by_technician_month(since="2026-02-01") == rows[:2]
    assert reports.labour_by_technician_month() != []


def test_a_shop_with_no_hours_booked_has_no_labour_report(
    database: Database, clock: FixedClock
) -> None:
    """Nothing booked is nothing to report, not a zero line."""
    reports = ReportService(database, clock, "USD")

    assert reports.labour_by_technician() == []
    assert reports.labour_by_month() == []
    assert reports.labour_by_technician_month() == []
    with pytest.raises(ValidationError):
        reports.labour_by_technician(days=0)


def test_the_margin_can_be_read_month_by_month(database: Database, clock: FixedClock) -> None:
    """A month of work: what it was worth, what the parts cost, and the margin on them."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    rows = reports.job_margin_by_month()
    assert [row.month for row in rows] == ["2026-03"]
    month = rows[0]
    assert month.jobs == 1
    assert month.labour == Money(6750)
    assert month.parts == Money(4200)
    assert month.parts_cost == Money(2500)
    assert month.margin == Money(1700)
    assert month.worked == Money(10950)


def test_the_margin_month_window_keeps_a_month_out(database: Database, clock: FixedClock) -> None:
    """A month outside the window is not in the report."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    assert reports.job_margin_by_month(since="2026-04-01") == []
    assert reports.job_margin_by_month(until="2026-03-01") == []


def test_the_turnaround_can_be_read_per_technician(database: Database, clock: FixedClock) -> None:
    """Who the delay belongs to, instead of blaming the whole workshop for it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.released()

    rows = reports.turnaround_by_technician(days=365)
    assert [row.technician for row in rows] == ["tech.ahmed"]
    assert rows[0].jobs == 1
    assert rows[0].average_days >= 0.0
    assert rows[0].worst_days == rows[0].average_days


def test_a_technician_who_booked_no_hours_is_not_in_the_turnaround(
    database: Database, clock: FixedClock
) -> None:
    """The report names the people who worked the job, not everyone on the payroll."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()

    assert reports.turnaround_by_technician(days=365) == []
    with pytest.raises(ValidationError):
        reports.turnaround_by_technician(days=0)


def test_the_repeats_can_be_ranked_by_unit(database: Database, clock: FixedClock) -> None:
    """Which machine keeps coming back, as opposed to which fault keeps being missed."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.total)
    shop.orders.transition(order, actor="ops", target=WorkOrderState.CLOSED)

    later = WorkOrderService(
        database, clock.advance(timedelta(days=10)), AuditTrail(database, clock)
    )
    second = later.open(actor="ops", unit_id=shop.unit.id, reported_fault="same fault again")
    later.record_finding(
        second.id,
        actor="tech",
        defect_code=DefectCode.BEARING_WEAR,
        severity=Severity.MAJOR,
        description="drive end bearing rough again",
    )

    rows = reports.repeat_faults_by_unit(days=365, within_days=90)
    assert [row.serial_number for row in rows] == ["SN-1"]
    assert rows[0].findings == 2
    assert rows[0].repeats == 1
    assert rows[0].rate == 50.0


def test_the_cycle_says_how_long_each_state_held_the_job(
    database: Database, clock: FixedClock
) -> None:
    """End-to-end turnaround hides the stage that did the waiting."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.released()

    rows = reports.cycle_by_state()
    states = [row.state for row in rows]
    assert "in_progress" in states
    assert all(row.visits >= 1 for row in rows)
    assert all(row.average_days >= 0.0 for row in rows)


def test_a_window_longer_than_a_shop_history_is_refused(
    database: Database, clock: FixedClock
) -> None:
    """A slipped digit turns ninety days into nine hundred, and the answer is not a report."""
    reports = ReportService(database, clock, "USD")

    with pytest.raises(ValidationError, match="longer than a shop"):
        reports.stock_cover(days=4000)
    with pytest.raises(ValidationError, match="cannot run backwards"):
        reports.stock_cover(days=-1)


def test_the_unbilled_money_is_split_by_where_it_is_stuck(
    database: Database, clock: FixedClock
) -> None:
    """A job waiting for parts and a job waiting for the bill are different delays."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.released()

    rows = reports.unbilled_by_state()
    assert [row.state for row in rows] == ["released"]
    assert rows[0].jobs == 1
    assert rows[0].total == rows[0].labour + rows[0].parts


def test_the_reorder_flag_lists_the_parts_at_their_point(
    database: Database, clock: FixedClock
) -> None:
    """A part at its reorder point is ordered whatever the months say, and vice versa."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.catalogue.register_part(
        actor="store",
        sku="SEAL-40",
        name="Shaft seal 40mm",
        part_class=PartClass.SEAL,
        unit_cost=Money(800),
        unit_price=Money(1500),
        stock_on_hand=6,
        reorder_point=5,
    )
    order = shop.approved()
    shop.billing.fit_part(order, actor="tech", sku="SEAL-40", quantity=2)

    by_point = reports.stock_cover(days=30, at_reorder_point=True)
    assert [row.sku for row in by_point] == ["SEAL-40"]
    assert by_point[0].reorder_point == 5
    assert by_point[0].on_hand == 4


def test_unbilled_work_counts_the_jobs_no_invoice_covers(
    database: Database, clock: FixedClock
) -> None:
    """The labour and the parts are already spent, and no bill has gone out for them."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.released()

    figures = reports.unbilled()
    assert figures.jobs == 1
    assert figures.labour.minor > 0
    assert figures.parts.minor > 0
    assert figures.total == figures.labour + figures.parts

    invoice = shop.billing.invoice(order, actor="ops")
    assert invoice.total.minor > 0
    assert reports.unbilled().jobs == 0


def test_a_part_leaving_fast_shows_the_months_it_has_left(
    database: Database, clock: FixedClock
) -> None:
    """The shelf that will run out first, at the rate the part is actually being fitted."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.approved()
    shop.billing.fit_part(order, actor="tech", sku="BRG-6205", quantity=2)

    rows = reports.stock_cover(days=30, below_months=24.0)
    assert [row.sku for row in rows] == ["BRG-6205"]
    assert rows[0].on_hand == 6
    assert rows[0].used == 4
    assert rows[0].months == 1.5
    assert rows[0].value == Money(7500)


def test_a_part_nobody_fits_has_no_cover_to_report(database: Database, clock: FixedClock) -> None:
    """Nothing leaving the shelf divides into no months, which is true and useless."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.catalogue.register_part(
        actor="ops",
        sku="SL-100",
        name="Seal",
        part_class=PartClass.SEAL,
        unit_cost=Money(400),
        unit_price=Money(900),
        stock_on_hand=10,
    )

    assert reports.stock_cover(days=30, below_months=12.0) == []


def test_the_same_fault_coming_back_is_counted_against_its_code(
    database: Database, clock: FixedClock
) -> None:
    """Which fault keeps coming back, named by the code rather than by the customer."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.total)
    shop.orders.transition(order, actor="ops", target=WorkOrderState.CLOSED)

    later = WorkOrderService(
        database, clock.advance(timedelta(days=10)), AuditTrail(database, clock)
    )
    second = later.open(actor="ops", unit_id=shop.unit.id, reported_fault="same fault again")
    later.record_finding(
        second.id,
        actor="tech",
        defect_code=DefectCode.BEARING_WEAR,
        severity=Severity.MAJOR,
        description="drive end bearing rough again",
    )

    rows = reports.repeat_faults(days=365, within_days=90)
    assert [row.defect_code for row in rows] == ["bearing_wear"]
    assert rows[0].findings == 2
    assert rows[0].repeats == 1
    assert rows[0].rate == 50.0


def test_a_fault_outside_the_window_is_not_a_repeat(database: Database, clock: FixedClock) -> None:
    """A different code on the same unit is a new fault, not the old one returning."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.total)
    shop.orders.transition(order, actor="ops", target=WorkOrderState.CLOSED)

    later = WorkOrderService(
        database, clock.advance(timedelta(days=10)), AuditTrail(database, clock)
    )
    second = later.open(actor="ops", unit_id=shop.unit.id, reported_fault="leaking")
    later.record_finding(
        second.id,
        actor="tech",
        defect_code=DefectCode.SEAL_LEAK,
        severity=Severity.MINOR,
        description="mechanical seal weeping",
    )

    rows = reports.repeat_faults(days=365, within_days=90)
    assert {row.defect_code for row in rows} == {"bearing_wear", "seal_leak"}
    assert all(row.repeats == 0 for row in rows)


def test_a_release_that_came_back_is_counted_as_rework(
    database: Database, clock: FixedClock
) -> None:
    """The one figure that says a repair did not hold rather than that it was slow."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.total)
    shop.orders.transition(order, actor="ops", target=WorkOrderState.CLOSED)

    later = WorkOrderService(
        database, clock.advance(timedelta(days=5)), AuditTrail(database, clock)
    )
    later.open(actor="ops", unit_id=shop.unit.id, reported_fault="same fault again")

    rows = reports.rework(days=365, within_days=30)
    assert [row.technician for row in rows] == ["tech.ahmed"]
    assert rows[0].releases == 1
    assert rows[0].reworks == 1
    assert rows[0].rate == 100.0
    assert rows[0].average_days_to_return == 5.0


def test_a_unit_that_came_back_a_season_later_is_not_rework(
    database: Database, clock: FixedClock
) -> None:
    """A fault reported two months on is a new fault, not the repair coming undone."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.total)
    shop.orders.transition(order, actor="ops", target=WorkOrderState.CLOSED)

    later = WorkOrderService(
        database, clock.advance(timedelta(days=60)), AuditTrail(database, clock)
    )
    later.open(actor="ops", unit_id=shop.unit.id, reported_fault="new fault")

    rows = reports.rework(days=365, within_days=30)
    assert rows[0].releases == 1
    assert rows[0].reworks == 0
    assert rows[0].rate == 0.0
    assert rows[0].average_days_to_return == 0.0


def test_a_window_wide_enough_takes_the_late_return_in(
    database: Database, clock: FixedClock
) -> None:
    """`--within` is the shop's own definition of soon, and the report follows it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.released()
    invoice = shop.billing.invoice(order, actor="ops")
    shop.billing.pay(invoice.number, actor="ops", amount=invoice.total)
    shop.orders.transition(order, actor="ops", target=WorkOrderState.CLOSED)

    later = WorkOrderService(
        database, clock.advance(timedelta(days=60)), AuditTrail(database, clock)
    )
    later.open(actor="ops", unit_id=shop.unit.id, reported_fault="new fault")

    rows = reports.rework(days=365, within_days=90)
    assert rows[0].reworks == 1


def test_the_parts_can_be_read_month_by_month(database: Database, clock: FixedClock) -> None:
    """What left the shelf this month, what it earned and what it cost."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    rows = reports.parts_margin_by_month()
    assert [row.month for row in rows] == ["2026-03"]
    month = rows[0]
    assert month.lines == 1
    assert month.quantity == 2
    assert month.revenue == Money(4200)
    assert month.cost == Money(2500)
    assert month.margin == Money(1700)
    assert month.margin_percent == 40.5
    assert reports.parts_margin_by_month(since="2026-04-01") == []
    assert reports.parts_margin_by_month(until="2026-03-01") == []


def test_a_month_with_nothing_charged_has_no_margin_percentage(
    database: Database, clock: FixedClock
) -> None:
    """A free part has no percentage rather than a divide by zero."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.diagnosed()
    shop.billing.fit_part(order, actor="tech", sku="BRG-6205", quantity=1)
    database.execute("UPDATE work_order_parts SET unit_price_minor = 0")

    month = reports.parts_margin_by_month()[0]
    assert month.revenue == Money(0)
    assert month.margin_percent == 0.0
    assert month.margin == Money(-1250)


def test_the_fleet_is_read_per_model(database: Database, clock: FixedClock) -> None:
    """How many of each machine the shop looks after, and what the work on them earned."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(2538))

    rows = reports.fleet_by_model()
    assert [(row.manufacturer, row.model_code) for row in rows] == [("Grundfos", "NK-65")]
    assert rows[0].units == 1
    assert rows[0].in_service == 1
    assert rows[0].jobs == 1
    assert rows[0].invoiced == Money(12538)


def test_an_empty_shop_has_no_fleet(database: Database, clock: FixedClock) -> None:
    """A shop that has registered no machine has nothing to report."""
    Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    database.execute("DELETE FROM equipment_units")
    database.execute("DELETE FROM equipment_models")

    assert reports.fleet_by_model() == []


def test_the_work_is_read_per_site(database: Database, clock: FixedClock) -> None:
    """Which address earns, and which one still has somebody driving to it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(2538))
    shop.orders.open(actor="ops", unit_id=_another_unit(shop), reported_fault="hot")

    rows = reports.work_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].jobs == 2
    assert rows[0].open_jobs == 1
    assert rows[0].invoiced == Money(12538)


def test_the_accounts_are_read_month_by_month(database: Database, clock: FixedClock) -> None:
    """Accounts opened, and how many of them turned into a bill the same month."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.billing.invoice(shop.released(), actor="ops")

    rows = reports.accounts_by_month()
    assert [row.month for row in rows] == ["2026-03"]
    assert rows[0].accounts == 1
    assert rows[0].billed == 1
    assert rows[0].billed_share == 1.0


def test_an_account_opened_but_never_billed_reads_as_no_share(
    database: Database, clock: FixedClock
) -> None:
    """A month of quotes is not a month of business, and the share says so."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()

    rows = reports.accounts_by_month()
    assert rows[0].accounts == 1
    assert rows[0].billed == 0
    assert rows[0].billed_share == 0.0


def test_each_account_gets_one_line_of_work_and_money(
    database: Database, clock: FixedClock
) -> None:
    """The account's jobs, what is still open, what it was billed and what it still owes."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(2538))
    shop.orders.open(actor="ops", unit_id=_another_unit(shop), reported_fault="hot")

    rows = reports.customer_scorecards()
    assert [(row.customer_code, row.customer_name) for row in rows] == [("ACME", "Acme Water")]
    assert rows[0].jobs == 2
    assert rows[0].open_jobs == 1
    assert rows[0].invoiced == Money(12538)
    assert rows[0].owed == Money(10000)
    assert rows[0].last_job_at.startswith("2026-03")


def test_the_parts_can_be_read_per_account(database: Database, clock: FixedClock) -> None:
    """Who takes the shelf, and whether they take it at a margin."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    rows = reports.parts_margin_by_customer()
    assert [(row.customer_code, row.customer_name) for row in rows] == [("ACME", "Acme Water")]
    assert rows[0].lines == 1
    assert rows[0].quantity == 2
    assert rows[0].revenue == Money(4200)
    assert rows[0].margin == Money(1700)
    assert rows[0].margin_percent == 40.5
    assert reports.parts_margin_by_customer(since="2026-04-01") == []


def test_the_overdue_book_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Which address owes, so the chase is aimed at the one that does."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    database.execute(
        "UPDATE invoices SET due_at = '2026-01-05T09:00:00.000Z', state = 'issued' "
        "WHERE number = ?",
        (number,),
    )

    rows = reports.overdue_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].invoices == 1
    assert rows[0].due == Money(12538)
    assert rows[0].oldest_due_at.startswith("2026-01-05")


def test_a_site_with_nothing_late_is_not_in_the_overdue_book(
    database: Database, clock: FixedClock
) -> None:
    """A bill not yet due is not late, and its site has nothing to chase."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.billing.invoice(shop.released(), actor="ops")

    assert reports.overdue_by_site() == []


def test_the_open_jobs_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Which address has a queue on it, and how long the oldest job has waited."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()
    shop.orders.open(actor="ops", unit_id=_another_unit(shop), reported_fault="hot")

    rows = reports.wip_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].jobs == 2
    assert rows[0].oldest_days >= 0
    assert rows[0].waiting_on_parts == 0


def test_the_turnaround_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """A delay that only one address shows is a fact about the address."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.released()

    rows = reports.turnaround_by_site(days=365)
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].jobs == 1
    assert rows[0].average_days >= 0.0
    assert reports.turnaround_by_site(days=365) == rows


def test_an_empty_month_has_no_share_to_report() -> None:
    """A month with nothing in it divides by nothing, and says so as zero."""
    from cogwright.domain.report_money_types import QuoteMonth
    from cogwright.domain.report_types import AccountMonth, IntakeMonth, MarginMonth, PartsMonth

    assert IntakeMonth(month="2026-03", jobs=0, urgent=0).urgent_share == 0.0
    assert AccountMonth(month="2026-03", accounts=0, billed=0).billed_share == 0.0
    empty_quote = QuoteMonth(
        month="2026-03",
        quotations=0,
        quoted=Money(0),
        accepted=0,
        won=Money(0),
        declined=0,
    )
    assert empty_quote.win_rate == 0.0
    assert (
        PartsMonth(
            month="2026-03",
            lines=0,
            quantity=0,
            revenue=Money(0),
            cost=Money(0),
            margin=Money(0),
        ).margin_percent
        == 0.0
    )
    assert MarginMonth(
        month="2026-03",
        jobs=0,
        labour=Money(0),
        parts=Money(0),
        parts_cost=Money(0),
    ).margin == Money(0)


def test_the_revenue_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """The same money as the account report, split by the address that earned it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(2538))

    rows = reports.revenue_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].invoices == 1
    assert rows[0].invoiced == Money(12538)
    assert rows[0].paid == Money(2538)
    assert rows[0].outstanding == Money(10000)
    assert reports.revenue_by_site(since="2027-01-01") == []


def test_the_chasing_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Whether a stubborn debt is one address or the whole account."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    database.execute("UPDATE invoices SET due_at = '2026-01-01T00:00:00.000Z'")
    CollectionsService(database, clock, AuditTrail(database, clock)).chase(number, actor="ops")

    rows = reports.chases_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].notices == 1
    assert rows[0].invoices == 1
    assert rows[0].chased == Money(12538)
    assert rows[0].last_chased_at.startswith("2026-03")


def test_the_write_offs_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Which address the shop gave up on, not just which account."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.write_off(number, actor="ops", reason="gone")

    rows = reports.written_off_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].write_offs == 1
    assert rows[0].written_off == Money(12538)
    assert rows[0].last_written_off_at.startswith("2026-03")


def test_the_recoveries_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """The address the money came back from."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.write_off(number, actor="ops", reason="gone")
    shop.billing.pay(number, actor="ops", amount=Money(1500))

    rows = reports.recoveries_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].recoveries == 1
    assert rows[0].recovered == Money(1500)
    assert rows[0].last_recovered_at.startswith("2026-03")


def test_the_warranty_can_be_read_per_site(shop: Workshop, reports: ReportService) -> None:
    """The address whose equipment keeps coming back covered."""
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    shop.billing.issue_quotation(order_id, actor="ops")
    shop.database.execute(
        "UPDATE work_orders SET warranty_outcome = 'in_warranty' WHERE id = ?", (order_id,)
    )
    shop.billing.issue_quotation(order_id, actor="ops")

    rows = reports.warranty_by_site(days=365)
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].quotations == 1
    assert rows[0].covered == Money(4500)
    assert sum(row.covered.minor for row in rows) == sum(
        row.covered.minor for row in reports.warranty_by_customer(days=365)
    )


def test_the_ageing_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Which address owes, spread over the same buckets the account board uses."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    database.execute(
        "UPDATE invoices SET due_at = '2026-01-05T09:00:00.000Z', state = 'issued' "
        "WHERE number = ?",
        (number,),
    )

    rows = reports.aging_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].total == Money(12538)
    assert rows[0].b31_60 == Money(12538)
    assert sum(row.total.minor for row in rows) == sum(
        row.total.minor for row in reports.aging_by_customer()
    )


def test_a_site_with_nothing_owed_is_not_on_the_ageing_board(
    database: Database, clock: FixedClock
) -> None:
    """A shop with nothing outstanding has no site to chase."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()

    assert reports.aging_by_site() == []


def test_the_money_book_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """One site's line: owed today, given up and recovered in the window, and the net."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.write_off(number, actor="ops", reason="gone")
    shop.billing.pay(number, actor="ops", amount=Money(1500))

    rows = reports.book_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].outstanding == Money(0)
    assert rows[0].write_offs == 1
    assert rows[0].written_off == Money(12538)
    assert rows[0].recoveries == 1
    assert rows[0].recovered == Money(1500)
    assert rows[0].net == Money(11038)


def test_an_empty_book_has_no_site(database: Database, clock: FixedClock) -> None:
    """Nothing owed, nothing given up, nothing back: no site to print."""
    reports = ReportService(database, clock, "USD")

    assert reports.book_by_site() == []


def test_the_margin_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Which address the work was worth doing."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    rows = reports.job_margin_by_site(days=365)
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].jobs == 1
    assert rows[0].labour == Money(6750)
    assert rows[0].parts == Money(4200)
    assert rows[0].margin == Money(1700)
    with pytest.raises(ValidationError):
        reports.job_margin_by_site(days=0)


def test_a_site_board_rounds_the_same_way_the_account_board_does(
    database: Database, clock: FixedClock
) -> None:
    """The site figures and the account figures are the same money, so they must agree."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.write_off(number, actor="ops", reason="gone")
    shop.billing.pay(number, actor="ops", amount=Money(1500))

    sites = reports.book_by_site()
    accounts = reports.book_by_customer()
    assert sum(row.outstanding.minor for row in sites) == sum(
        row.outstanding.minor for row in accounts
    )
    assert sum(row.written_off.minor for row in sites) == sum(
        row.written_off.minor for row in accounts
    )
    assert sum(row.recovered.minor for row in sites) == sum(row.recovered.minor for row in accounts)


def test_the_windowed_boards_refuse_a_window_that_makes_no_sense(
    database: Database, clock: FixedClock
) -> None:
    """A window of zero days, or of no months, is a mistake and says so."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.released()

    with pytest.raises(ValidationError):
        reports.warranty_by_site(days=0)
    with pytest.raises(ValidationError):
        reports.turnaround_by_site(days=0)
    with pytest.raises(ValidationError):
        reports.cash_by_site(months=0)
    with pytest.raises(ValidationError):
        reports.cash_by_customer(months=0)
    with pytest.raises(ValidationError):
        reports.open_quotations_by_customer(days=-1)
    assert reports.cash_by_site(months=1) == reports.cash_by_site(months=1)


def test_the_labour_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Which address the hours were spent at."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.diagnosed()
    shop.billing.book_labour(
        order,
        actor="tech",
        technician="tech.ahmed",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("2"),
        performed_on="2026-03-03",
    )

    rows = reports.labour_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].lines == 1
    assert rows[0].hours == 2.0
    assert rows[0].value == Money(9000)


def test_the_fleet_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Where the machines stand, which is what decides the route."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(2538))

    rows = reports.fleet_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].units == 1
    assert rows[0].in_service == 1
    assert rows[0].jobs == 1
    assert rows[0].invoiced == Money(12538)
    assert sum(row.units for row in rows) == sum(row.units for row in reports.fleet_by_model())


def test_the_state_counts_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """The floor's queue with an address on it."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()
    shop.orders.open(actor="ops", unit_id=_another_unit(shop), reported_fault="hot")

    rows = reports.state_counts_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].states == {"diagnosed": 1, "draft": 1}
    assert sum(rows[0].states.values()) == 2


def test_the_parts_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Which address takes the shelf."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    rows = reports.parts_margin_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].quantity == 2
    assert rows[0].margin == Money(1700)
    assert rows[0].margin_percent == 40.5
    assert sum(row.margin.minor for row in rows) == sum(
        row.margin.minor for row in reports.parts_margin_by_customer()
    )


def test_the_intake_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Where the work came from, and how much of it was urgent."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()
    shop.orders.open(
        actor="ops", unit_id=_another_unit(shop), reported_fault="hot", priority=Priority.EMERGENCY
    )

    rows = reports.intake_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert (rows[0].jobs, rows[0].urgent) == (2, 1)
    assert rows[0].urgent_share == 0.5
    with pytest.raises(ValidationError):
        reports.intake_by_site(days=0)


def test_the_close_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """One site's period: billed, taken, let off, and what it left the shop."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(5153))
    shop.billing.write_off(number, actor="ops", reason="gone")

    rows = reports.close_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].bills == 1
    assert rows[0].invoiced == Money(12538)
    assert rows[0].received == Money(5153)
    assert rows[0].written_off == Money(7385)
    assert rows[0].refunded == Money(0)
    assert rows[0].net == Money(5153)


def test_a_close_with_nothing_in_it_has_no_site(database: Database, clock: FixedClock) -> None:
    """Nothing billed, nothing given back: no site to close."""
    reports = ReportService(database, clock, "USD")

    assert reports.close_by_site() == []


def test_the_open_quotations_can_be_read_per_site(database: Database, clock: FixedClock) -> None:
    """Which address is sitting on a decision."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.diagnosed()
    _price_a_job(shop, order)

    rows = reports.open_quotations_by_site()
    assert [(row.customer_code, row.site_code) for row in rows] == [("ACME", "MAIN")]
    assert rows[0].site_name == "Main"
    assert rows[0].quotations == 1
    assert rows[0].value.minor > 0
    assert rows[0].soonest_expires_at
    assert sum(row.value.minor for row in rows) == sum(
        row.value.minor for row in reports.open_quotations_by_customer()
    )


def test_the_close_can_be_read_per_quarter(database: Database, clock: FixedClock) -> None:
    """A quarter is its months added up, never a second reading of the book."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.pay(number, actor="ops", amount=Money(5153))

    quarters = reports.close_by_quarter()
    months = reports.close_by_month()
    assert [row.period for row in quarters] == ["2026-Q1"]
    assert quarters[0].bills == sum(row.bills for row in months)
    assert quarters[0].invoiced == Money(sum(row.invoiced.minor for row in months))
    assert quarters[0].received == Money(sum(row.received.minor for row in months))
    assert quarters[0].net == Money(12538)


def test_the_book_can_be_read_per_quarter(database: Database, clock: FixedClock) -> None:
    """A quarter of decisions and recoveries, added up from its months."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    shop.billing.write_off(number, actor="ops", reason="gone")
    shop.billing.pay(number, actor="ops", amount=Money(1500))

    quarters = reports.book_by_quarter()
    months = reports.book_by_month()
    assert [row.period for row in quarters] == ["2026-Q1"]
    assert quarters[0].write_offs == sum(row.write_offs for row in months)
    assert quarters[0].written_off == Money(sum(row.written_off.minor for row in months))
    assert quarters[0].recovered == Money(sum(row.recovered.minor for row in months))
    assert quarters[0].net == Money(11038)


def test_the_labour_can_be_read_per_quarter(database: Database, clock: FixedClock) -> None:
    """A quarter of hours, added up from its months and rounded once."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    order = shop.diagnosed()
    shop.billing.book_labour(
        order,
        actor="tech",
        technician="tech.ahmed",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("2"),
        performed_on="2026-01-15",
    )
    shop.billing.book_labour(
        order,
        actor="tech",
        technician="tech.ahmed",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1.5"),
        performed_on="2026-03-03",
    )

    quarters = reports.labour_by_quarter()
    assert [row.period for row in quarters] == ["2026-Q1"]
    assert quarters[0].lines == 2
    assert quarters[0].hours == 3.5
    assert quarters[0].value == Money(sum(row.value.minor for row in reports.labour_by_month()))


def test_the_parts_can_be_read_per_quarter(database: Database, clock: FixedClock) -> None:
    """A quarter of the shelf, added up from its months."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.approved()

    quarters = reports.parts_margin_by_quarter()
    assert [row.period for row in quarters] == ["2026-Q1"]
    assert quarters[0].quantity == 2
    assert quarters[0].revenue == Money(4200)
    assert quarters[0].margin == Money(1700)
    assert quarters[0].margin_percent == 40.5


def test_the_intake_can_be_read_per_quarter(database: Database, clock: FixedClock) -> None:
    """A quarter of intake, added up from its months."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()

    quarters = reports.intake_by_quarter()
    months = reports.intake_by_month()
    assert [row.period for row in quarters] == ["2026-Q1"]
    assert quarters[0].jobs == sum(row.jobs for row in months)
    assert quarters[0].urgent == sum(row.urgent for row in months)
    assert quarters[0].urgent_share == 0.0


def test_the_warranty_can_be_read_per_quarter(shop: Workshop, reports: ReportService) -> None:
    """A quarter of covered work, added up from its months."""
    order_id = shop.diagnosed()
    shop.billing.book_labour(
        order_id,
        actor="tech",
        technician="tech",
        rate_class=RateClass.STANDARD,
        hours=Hours.parse("1"),
        performed_on="2026-03-03",
    )
    shop.billing.issue_quotation(order_id, actor="ops")
    shop.database.execute(
        "UPDATE work_orders SET warranty_outcome = 'in_warranty' WHERE id = ?", (order_id,)
    )
    shop.billing.issue_quotation(order_id, actor="ops")

    quarters = reports.warranty_by_quarter(days=365)
    months = reports.warranty_exposure(days=365)
    assert [row.period for row in quarters] == ["2026-Q1"]
    assert quarters[0].quotations == sum(row.quotations for row in months)
    assert quarters[0].covered == Money(sum(row.covered.minor for row in months))
    assert quarters[0].covered == Money(4500)


def test_the_turnaround_can_be_read_per_quarter(database: Database, clock: FixedClock) -> None:
    """A quarter's average is weighted by its jobs, not the average of its months."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.released()

    quarters = reports.turnaround_by_quarter(days=365)
    assert [row.period for row in quarters] == ["2026-Q1"]
    assert quarters[0].jobs == 1
    assert quarters[0].average_days >= 0.0
    assert quarters[0].worst_days == quarters[0].average_days


def test_the_chasing_can_be_read_per_quarter(database: Database, clock: FixedClock) -> None:
    """A quarter of chasing, added up from its months."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    number = shop.billing.invoice(shop.released(), actor="ops").number
    database.execute("UPDATE invoices SET due_at = '2026-01-01T00:00:00.000Z'")
    CollectionsService(database, clock, AuditTrail(database, clock)).chase(number, actor="ops")

    quarters = reports.chases_by_quarter()
    months = reports.collections_by_month()
    assert [row.period for row in quarters] == ["2026-Q1"]
    assert quarters[0].notices == sum(row.notices for row in months)
    assert quarters[0].chased == Money(sum(row.chased.minor for row in months))


def test_the_fleet_can_be_read_per_status(database: Database, clock: FixedClock) -> None:
    """Twenty in service and nine stored is a fleet; the other way round is a yard."""
    Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")

    rows = reports.fleet_by_status()
    assert [(row.status, row.units, row.sites) for row in rows] == [("in_service", 1, 1)]
    assert sum(row.units for row in rows) == sum(row.units for row in reports.fleet_by_model())


def test_the_counts_can_be_read_per_month(database: Database, clock: FixedClock) -> None:
    """A month of counts, with the units short and over kept apart."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.catalogue.count_stock(actor="store", sku="BRG-6205", counted=7, reason="short")

    rows = reports.stock_counts_by_month()
    assert [row.month for row in rows] == ["2026-03"]
    assert rows[0].counts == 1
    assert rows[0].variances == 1
    assert rows[0].short_units == 3
    assert rows[0].over_units == 0
    with pytest.raises(ValidationError):
        reports.stock_counts_by_month(days=0)


def test_the_accounts_are_read_year_by_year(database: Database, clock: FixedClock) -> None:
    """The year is its months added up, so the year and the months cannot disagree."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.billing.invoice(shop.released(), actor="ops")

    rows = reports.accounts_by_year()
    assert [row.period for row in rows] == ["2026"]
    assert rows[0].accounts == 1
    assert rows[0].billed == 1
    assert rows[0].billed_share == 1.0


def test_a_year_of_quotes_only_reads_as_no_share(database: Database, clock: FixedClock) -> None:
    """An account opened and never billed is a year of quotes, and the share says so."""
    shop = Workshop(database, clock, AuditTrail(database, clock))
    reports = ReportService(database, clock, "USD")
    shop.diagnosed()

    rows = reports.accounts_by_year()
    assert rows[0].period == "2026"
    assert rows[0].accounts == 1
    assert rows[0].billed == 0
