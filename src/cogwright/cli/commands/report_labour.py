"""`cogwright report labour`: the hours booked, and what they cost to sell."""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_types import LabourMonth, TechnicianHours, TechnicianMonth
from cogwright.specs.errors import NoResultError, UsageError

LABOUR_PERIOD_BOARD = Board(
    build=lambda row: {
        "period": row.period,
        "lines": row.lines,
        "hours": f"{row.hours:.2f}",
        "value": row.value.render(),
    },
    columns=(
        ("QUARTER", "period"),
        ("LINES", "lines"),
        ("HOURS", "hours"),
        ("VALUE", "value"),
    ),
    empty="no hours were booked in that window",
)


@click.command("labour")
@click.option(
    "--days",
    "days",
    default=None,
    type=int,
    help="Only count hours worked in the last this many days.",
)
@click.option("--since", "since", default=None, help="Start of the window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the window, exclusive.")
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site the hours were worked at.",
)
@click.option(
    "--by-quarter",
    "by_quarter",
    is_flag=True,
    help="One line per calendar quarter, added up from its months.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="One line per month of hours instead of one line per technician.",
)
@click.option(
    "--by-rate-class",
    "by_rate_class",
    is_flag=True,
    help="One line per rate class the hours were charged at.",
)
@click.option(
    "--by-year",
    "by_year",
    is_flag=True,
    help="One line per calendar year, added up from its months.",
)
@click.option(
    "--by-technician-month",
    "by_technician_month",
    is_flag=True,
    help="One line per technician per month, so a name can be read down the column.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the busiest this many technicians.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def labour_command(
    ctx: click.Context,
    days: int | None,
    since: str | None,
    until: str | None,
    by_site: bool,
    by_month: bool,
    by_quarter: bool,
    by_year: bool,
    by_rate_class: bool,
    by_technician_month: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Hours booked, per technician or per month, and what those hours were worth.

    The value is what the lines were worth at the rate captured on each one, not at today's
    rate card, so last quarter does not move every time the shop raises its prices. Hours are
    read from the work booked, not from the bills sent, because the hours were spent either
    way.
    """
    if days is not None and since is not None:
        raise UsageError("give --days or --since, not both")
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if by_quarter:
            emit_board(
                LABOUR_PERIOD_BOARD,
                service.labour_by_quarter(since=since, until=until),
                as_json=as_json,
            )
            return
        if by_rate_class:
            classes = service.labour_by_rate_class(since=since, until=until)
            if top is not None:
                classes = classes[: checked_top(top)]
            emit_board(LABOUR_RATE_CLASS_BOARD, classes, as_json=as_json)
            return
        if by_year:
            emit_board(
                LABOUR_PERIOD_BOARD,
                service.labour_by_year(since=since, until=until),
                as_json=as_json,
            )
            return
        if by_site:
            places = service.labour_by_site(since=since, until=until)
            if top is not None:
                places = places[: checked_top(top)]
            emit_board(LABOUR_SITE_BOARD, places, as_json=as_json)
            return
        if by_month:
            _emit_labour_months(service.labour_by_month(since=since, until=until), as_json=as_json)
            return
        if by_technician_month:
            _emit_technician_months(
                service.labour_by_technician_month(since=since, until=until), as_json=as_json
            )
            return
        technicians = service.labour_by_technician(days=days, since=since, until=until)
    if top is not None:
        technicians = technicians[: checked_top(top)]
    _emit_technicians(technicians, as_json=as_json)


def _emit_technicians(rows: list[TechnicianHours], *, as_json: bool) -> None:
    """One line per technician, busiest first, with the hours and what they were worth."""
    if as_json:
        emit_json(
            [
                {
                    "technician": row.technician,
                    "lines": row.lines,
                    "hours": row.hours,
                    "value": row.value.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["TECHNICIAN", "LINES", "HOURS", "VALUE"],
            [
                [row.technician, str(row.lines), f"{row.hours:.2f}", row.value.render()]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no hours were booked in that window")


def _emit_labour_months(rows: list[LabourMonth], *, as_json: bool) -> None:
    """One line per month of booked hours, newest first."""
    if as_json:
        emit_json(
            [
                {
                    "month": row.month,
                    "lines": row.lines,
                    "hours": row.hours,
                    "value": row.value.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MONTH", "LINES", "HOURS", "VALUE"],
            [[row.month, str(row.lines), f"{row.hours:.2f}", row.value.render()] for row in rows],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no hours were booked in that window")


def _emit_technician_months(rows: list[TechnicianMonth], *, as_json: bool) -> None:
    """One line per technician per month, newest month first, the busiest name first in it."""
    if as_json:
        emit_json(
            [
                {
                    "technician": row.technician,
                    "month": row.month,
                    "lines": row.lines,
                    "hours": row.hours,
                    "value": row.value.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["TECHNICIAN", "MONTH", "LINES", "HOURS", "VALUE"],
            [
                [row.technician, row.month, str(row.lines), f"{row.hours:.2f}", row.value.render()]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no hours were booked in that window")


LABOUR_RATE_CLASS_BOARD = Board(
    build=lambda row: {
        "rate_class": row.rate_class,
        "lines": row.lines,
        "hours": f"{row.hours:.2f}",
        "value": row.value.render(),
    },
    columns=(
        ("RATE CLASS", "rate_class"),
        ("LINES", "lines"),
        ("HOURS", "hours"),
        ("VALUE", "value"),
    ),
    empty="no hours were booked in that window",
)

LABOUR_SITE_BOARD = Board(
    build=lambda row: {
        "customer": row.customer_code,
        "site": row.site_code,
        "name": row.site_name,
        "lines": row.lines,
        "hours": f"{row.hours:.2f}",
        "value": row.value.render(),
    },
    columns=(
        ("CUSTOMER", "customer"),
        ("SITE", "site"),
        ("NAME", "name"),
        ("LINES", "lines"),
        ("HOURS", "hours"),
        ("VALUE", "value"),
    ),
    empty="no hours were booked in that window",
)
