"""The work shapes: a job waiting, an intake count and a turnaround line."""

from __future__ import annotations

from cogwright.domain.report_types_work import (
    CustomerTurnaround,
    CustomerWip,
    IntakeCount,
    SiteWip,
    TurnaroundMonth,
    WipRow,
)


def test_a_wip_row_names_the_job_and_its_age() -> None:
    row = WipRow(
        number="WO-2026-00001",
        state="in_progress",
        priority="normal",
        customer_code="ACME",
        serial_number="SN-1",
        days_open=11,
        bucket="1-30",
    )
    assert row.number == "WO-2026-00001"
    assert row.days_open == 11


def test_a_customer_wip_line_carries_the_oldest_job_and_the_parts_wait() -> None:
    row = CustomerWip(
        customer_code="ACME",
        customer_name="Acme Water",
        jobs=3,
        oldest_days=9,
        oldest_bucket="1-30",
        waiting_on_parts=1,
    )
    assert row.waiting_on_parts == 1
    assert row.to_json()["name"] == "Acme Water"


def test_a_site_wip_line_carries_the_site() -> None:
    row = SiteWip(
        customer_code="ACME",
        site_code="MAIN",
        site_name="Main works",
        jobs=1,
        oldest_days=4,
        oldest_bucket="current",
        waiting_on_parts=0,
    )
    assert row.site_code == "MAIN"


def test_an_intake_count_keeps_the_urgent_ones_apart() -> None:
    row = IntakeCount(jobs=4, urgent=1)
    assert row.to_json() == {"jobs": 4, "urgent": 1}


def test_a_turnaround_month_is_an_average_and_a_worst() -> None:
    row = TurnaroundMonth(month="2026-03", jobs=2, average_days=3.5, worst_days=6.0)
    assert row.average_days == 3.5


def test_a_customer_turnaround_line_carries_both_figures() -> None:
    row = CustomerTurnaround(
        customer_code="ACME", customer_name="Acme Water", jobs=2, average_days=3.5, worst_days=7.0
    )
    assert row.worst_days == 7.0
