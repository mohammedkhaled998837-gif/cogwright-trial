"""`cogwright report turnaround`: how long a job waits, and who it waited on."""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_types import (
    CustomerTurnaround,
    SiteTurnaround,
    TechnicianTurnaround,
    TurnaroundMonth,
)
from cogwright.specs.errors import NoResultError, UsageError

TURNAROUND_PERIOD_BOARD = Board(
    build=lambda row: {
        "period": row.period,
        "jobs": row.jobs,
        "average_days": row.average_days,
        "worst_days": row.worst_days,
    },
    columns=(
        ("QUARTER", "period"),
        ("JOBS", "jobs"),
        ("AVERAGE", "average_days"),
        ("WORST", "worst_days"),
    ),
    empty="no job was released in that window",
)


@click.command("turnaround")
@click.option("--days", default=90, show_default=True, help="Window to report over.")
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of one figure for the shop.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="One line per month of release instead of one figure for the window.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the slowest this many accounts, in the per-account view.",
)
@click.option(
    "--by-technician",
    "by_technician",
    is_flag=True,
    help="One line per technician who worked the job instead of one figure for the shop.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site the job was opened for.",
)
@click.option(
    "--by-quarter",
    "by_quarter",
    is_flag=True,
    help="One line per calendar quarter, weighted by the jobs in it.",
)
@click.option(
    "--by-year",
    "by_year",
    is_flag=True,
    help="One line per calendar year, weighted by the jobs in it.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def turnaround_command(
    ctx: click.Context,
    days: int,
    by_customer: bool,
    by_month: bool,
    by_technician: bool,
    by_site: bool,
    by_quarter: bool,
    by_year: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Average and worst days from opening to release; `--by-customer` and `--by-month` split it."""
    splits = [
        name
        for name, on in (
            ("--by-customer", by_customer),
            ("--by-month", by_month),
            ("--by-technician", by_technician),
            ("--by-site", by_site),
            ("--by-quarter", by_quarter),
            ("--by-year", by_year),
        )
        if on
    ]
    if len(splits) > 1:
        raise UsageError("one split at a time: " + " or ".join(splits))
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if by_quarter or by_year:
            periods = (
                service.turnaround_by_year(days=days)
                if by_year
                else service.turnaround_by_quarter(days=days)
            )
            emit_board(TURNAROUND_PERIOD_BOARD, periods, as_json=as_json)
            return
        if by_site:
            sites = service.turnaround_by_site(days=days)
            if top is not None:
                sites = sites[: checked_top(top)]
            _emit_turnaround_sites(sites, as_json=as_json)
            return
        if by_technician:
            people = service.turnaround_by_technician(days=days)
            if top is not None:
                people = people[: checked_top(top)]
            _emit_turnaround_technicians(people, as_json=as_json)
            return
        if by_customer:
            accounts = service.turnaround_by_customer(days=days)
            if top is not None:
                accounts = accounts[: checked_top(top)]
            _emit_turnaround_customers(accounts, as_json)
            return
        if by_month:
            _emit_turnaround_months(service.turnaround_by_month(days=days), as_json)
            return
        report = service.turnaround(days=days)
    payload = {
        "jobs": report.jobs,
        "average_days": report.average_days,
        "worst_days": report.worst_days,
    }
    if as_json:
        emit_json(payload, sys.stdout)
    elif report.jobs:
        emit_table(
            ["METRIC", "DAYS"],
            [
                ["jobs released", str(report.jobs)],
                ["average", f"{report.average_days:.2f}"],
                ["worst", f"{report.worst_days:.2f}"],
            ],
            sys.stdout,
        )
    if report.jobs == 0:
        raise NoResultError("no job was released in that window", days=days)


def _emit_turnaround_technicians(rows: list[TechnicianTurnaround], *, as_json: bool) -> None:
    """One line per technician, slowest first, with the worst job beside the average.

    A technician with one job that sat for a month and one that went out in a day reads the
    same average as two that each took a fortnight, and the worst column is what tells the
    two apart.
    """
    if as_json:
        emit_json(
            [
                {
                    "technician": row.technician,
                    "jobs": row.jobs,
                    "average_days": row.average_days,
                    "worst_days": row.worst_days,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["TECHNICIAN", "JOBS", "AVERAGE", "WORST"],
            [
                [
                    row.technician,
                    str(row.jobs),
                    f"{row.average_days:.2f}",
                    f"{row.worst_days:.2f}",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no job was released in that window")


def _emit_turnaround_customers(rows: list[CustomerTurnaround], as_json: bool) -> None:
    """One line per account, slowest first, so the delay has a name on it.

    The average is printed beside the worst because one job that sat for a month and nine
    that went out in a day is a different problem from ten that each took three days, and the
    two lines read identically without the worst.
    """
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "name": row.customer_name,
                    "jobs": row.jobs,
                    "average_days": row.average_days,
                    "worst_days": row.worst_days,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "JOBS", "AVERAGE", "WORST"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.jobs),
                    f"{row.average_days:.2f}",
                    f"{row.worst_days:.2f}",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no job was released in that window")


def _emit_turnaround_months(rows: list[TurnaroundMonth], as_json: bool) -> None:
    """One line per month of release, newest first, for spotting the month that went wrong."""
    if as_json:
        emit_json(
            [
                {
                    "month": row.month,
                    "jobs": row.jobs,
                    "average_days": row.average_days,
                    "worst_days": row.worst_days,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MONTH", "JOBS", "AVERAGE", "WORST"],
            [
                [row.month, str(row.jobs), f"{row.average_days:.2f}", f"{row.worst_days:.2f}"]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no job was released in that window")


def _emit_turnaround_sites(rows: list[SiteTurnaround], *, as_json: bool) -> None:
    """One line per site, slowest first, with the worst job beside the average."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "jobs": row.jobs,
                    "average_days": row.average_days,
                    "worst_days": row.worst_days,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "JOBS", "AVERAGE", "WORST"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    str(row.jobs),
                    f"{row.average_days:.2f}",
                    f"{row.worst_days:.2f}",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no job was released in that window")
