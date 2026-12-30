"""`cogwright report`: whether the work held, and which units came back.

Two reports answer one question each: did the repair stick for this technician, and which
fault keeps returning. They live here so the operations module stays about throughput.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.commands.report_quality_faults import (
    MAX_WITHIN_DAYS,
    repeat_faults_command,
    rework_command,
)
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_types import (
    CollectionDays,
    CustomerCollection,
    StateCycle,
)
from cogwright.specs.errors import NoResultError, UsageError

__all__ = [
    "MAX_WITHIN_DAYS",
    "collection_command",
    "cycle_command",
    "register",
    "repeat_faults_command",
    "rework_command",
]


def register(group: click.Group) -> None:
    """Attach the quality reports to the report group."""
    for command in (rework_command, repeat_faults_command, cycle_command, collection_command):
        group.add_command(command)


@click.command("cycle")
@click.option(
    "--min-visits",
    "min_visits",
    type=int,
    default=1,
    show_default=True,
    help="Leave out states a job passed through fewer times than this.",
)
@click.option("--top", type=int, default=None, help="Show only the slowest few states.")
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def cycle_command(ctx: click.Context, min_visits: int, top: int | None, as_json: bool) -> None:
    """How long a job sits in each state, the state that holds work longest first."""
    if min_visits < 1:
        raise UsageError("--min-visits must be at least 1", min_visits=min_visits)
    with runtime_from(ctx) as runtime:
        rows: list[StateCycle] = runtime.reports().cycle_by_state(min_visits=min_visits)
    if top is not None:
        if top < 1:
            raise UsageError("--top must be at least 1", top=top)
        rows = rows[:top]
    if not rows:
        raise NoResultError("no job has moved yet")
    emit_board(CYCLE_BOARD, rows, as_json=as_json)


@click.command("collection")
@click.option(
    "--days", type=int, default=365, show_default=True, help="How far back to read invoices."
)
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of the shop-wide figure.",
)
@click.option(
    "--min-invoices",
    "min_invoices",
    type=int,
    default=1,
    show_default=True,
    help="Leave out accounts with fewer paid bills than this.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="One line per month of bills, so a slowing year shows month by month.",
)
@click.option(
    "--by-quarter",
    "by_quarter",
    is_flag=True,
    help="One line per calendar quarter, from the months behind it.",
)
@click.option(
    "--by-year",
    "by_year",
    is_flag=True,
    help="One line per calendar year, from the months behind it.",
)
@click.option("--top", type=int, default=None, help="Show only the slowest few accounts.")
@click.option("--json", "as_json", is_flag=True, help="Emit the figures as JSON.")
@click.pass_context
def collection_command(
    ctx: click.Context,
    days: int,
    by_customer: bool,
    by_month: bool,
    by_quarter: bool,
    by_year: bool,
    min_invoices: int,
    top: int | None,
    as_json: bool,
) -> None:
    """How long the shop waits to be paid, from the day each bill went out."""
    if days < 1:
        raise UsageError("--days must be at least 1", days=days)
    if sum((by_month, by_quarter, by_year, by_customer)) > 1:
        raise UsageError("pick one: --by-month, --by-quarter, --by-year or --by-customer")
    if (top is not None or min_invoices != 1) and not by_customer:
        raise UsageError(
            "--top and --min-invoices read the per-account board: add --by-customer",
            flags="by_customer",
        )
    with runtime_from(ctx) as runtime:
        if by_month or by_quarter or by_year:
            if by_year:
                months = runtime.reports().collection_days_by_year(days=days)
            elif by_quarter:
                months = runtime.reports().collection_days_by_quarter(days=days)
            else:
                months = runtime.reports().collection_days_by_month(days=days)
            if not months:
                raise NoResultError("no invoice has been paid in that window", days=days)
            if as_json:
                emit_json(
                    [
                        {
                            "month": row.month,
                            "paid_invoices": row.paid_invoices,
                            "average_days": row.average_days,
                            "worst_days": row.worst_days,
                        }
                        for row in months
                    ],
                    sys.stdout,
                )
                return
            emit_table(
                ["MONTH", "INVOICES", "AVERAGE DAYS", "WORST DAYS"],
                [
                    [
                        row.month,
                        str(row.paid_invoices),
                        f"{row.average_days:.2f}",
                        f"{row.worst_days:.2f}",
                    ]
                    for row in months
                ],
                sys.stdout,
            )
            return
        if by_customer:
            if min_invoices < 1:
                raise UsageError("--min-invoices must be at least 1", min_invoices=min_invoices)
            accounts: list[CustomerCollection] = runtime.reports().collection_days_by_customer(
                days=days, min_invoices=min_invoices
            )
            if top is not None:
                if top < 1:
                    raise UsageError("--top must be at least 1", top=top)
                accounts = accounts[:top]
            if not accounts:
                raise NoResultError("no invoice has been paid in that window", days=days)
            emit_board(COLLECTION_CUSTOMER_BOARD, accounts, as_json=as_json)
            return
        figures: CollectionDays = runtime.reports().collection_days(days=days)
    if figures.paid_invoices == 0:
        raise NoResultError("no invoice has been paid in that window", days=days)
    if as_json:
        emit_json(
            {
                "paid_invoices": figures.paid_invoices,
                "average_days": figures.average_days,
                "worst_days": figures.worst_days,
            },
            sys.stdout,
        )
        return
    emit_table(
        ["WHAT", "VALUE"],
        [
            ["INVOICES", str(figures.paid_invoices)],
            ["AVERAGE DAYS", f"{figures.average_days:.2f}"],
            ["WORST DAYS", f"{figures.worst_days:.2f}"],
        ],
        sys.stdout,
    )


COLLECTION_CUSTOMER_BOARD = Board(
    build=lambda row: {
        "customer": row.customer_code,
        "name": row.customer_name,
        "invoices": row.paid_invoices,
        "average_days": row.average_days,
        "worst_days": row.worst_days,
    },
    columns=(
        ("ACCOUNT", "customer"),
        ("NAME", "name"),
        ("INVOICES", "invoices"),
        ("AVERAGE", "average_days"),
        ("WORST", "worst_days"),
    ),
    empty="no invoice has been paid in that window",
)


CYCLE_BOARD = Board(
    build=lambda row: {
        "state": row.state,
        "visits": row.visits,
        "average_days": row.average_days,
        "worst_days": row.worst_days,
    },
    columns=(
        ("STATE", "state"),
        ("VISITS", "visits"),
        ("AVERAGE", "average_days"),
        ("WORST", "worst_days"),
    ),
    empty="no job has moved yet",
)
