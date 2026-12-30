"""`cogwright report intake`: what came through the door, and what it turned into."""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_types import IntakeMonth
from cogwright.specs.errors import NoResultError, UsageError

INTAKE_PERIOD_BOARD = Board(
    build=lambda row: {
        "period": row.period,
        "jobs": row.jobs,
        "urgent": row.urgent,
        "urgent_share": round(row.urgent_share, 4),
    },
    columns=(
        ("QUARTER", "period"),
        ("JOBS", "jobs"),
        ("URGENT", "urgent"),
        ("URGENT SHARE", "urgent_share"),
    ),
    empty="no job was taken in over that window",
)


@click.command("intake")
@click.option(
    "--days",
    "days",
    default=None,
    type=int,
    help="Only count jobs taken in over the last this many days.",
)
@click.option("--since", "since", default=None, help="Start of the window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the window, exclusive.")
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per month.",
)
@click.option(
    "--by-quarter",
    "by_quarter",
    is_flag=True,
    help="One line per calendar quarter, added up from its months.",
)
@click.option(
    "--by-year",
    "by_year",
    is_flag=True,
    help="One line per calendar year, added up from its months.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def intake_command(
    ctx: click.Context,
    days: int | None,
    since: str | None,
    until: str | None,
    by_site: bool,
    by_quarter: bool,
    by_year: bool,
    as_json: bool,
) -> None:
    """Jobs taken in each month, and how many of them were urgent.

    The month is the month the job was taken in, not the month it was finished, because the
    intake is what the shop had to staff for. A month where a third of the work was urgent is
    a different month from one where it was a tenth, whatever the totals say.
    """
    if days is not None and since is not None:
        raise UsageError("give --days or --since, not both")
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if by_quarter or by_year:
            periods = (
                service.intake_by_year(days=days, since=since, until=until)
                if by_year
                else service.intake_by_quarter(days=days, since=since, until=until)
            )
            emit_board(INTAKE_PERIOD_BOARD, periods, as_json=as_json)
            return
        if by_site:
            places = service.intake_by_site(days=days, since=since, until=until)
            emit_board(INTAKE_SITE_BOARD, places, as_json=as_json)
            return
        rows = service.intake_by_month(days=days, since=since, until=until)
    _emit_intake_months(rows, as_json=as_json)


def _emit_intake_months(rows: list[IntakeMonth], *, as_json: bool) -> None:
    """One line per month of intake, newest first, with the urgent share beside the counts."""
    if as_json:
        emit_json(
            [
                {
                    "month": row.month,
                    "jobs": row.jobs,
                    "urgent": row.urgent,
                    "urgent_share": round(row.urgent_share, 4),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MONTH", "JOBS", "URGENT", "URGENT SHARE"],
            [
                [
                    row.month,
                    str(row.jobs),
                    str(row.urgent),
                    f"{row.urgent_share * 100:.0f}%",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no job was taken in over that window")


INTAKE_SITE_BOARD = Board(
    build=lambda row: {
        "customer": row.customer_code,
        "site": row.site_code,
        "name": row.site_name,
        "jobs": row.jobs,
        "urgent": row.urgent,
        "urgent_share": round(row.urgent_share, 4),
    },
    columns=(
        ("CUSTOMER", "customer"),
        ("SITE", "site"),
        ("NAME", "name"),
        ("JOBS", "jobs"),
        ("URGENT", "urgent"),
        ("URGENT SHARE", "urgent_share"),
    ),
    empty="no job was taken in over that window",
)
