"""The cash report: money that actually moved, month by month.

Kept apart from the rest of the money reports because it is the only one read by someone
outside the shop - an accountant wants the cash, not the ageing - and because the totals
line under the table has to come from the same window as the rows above it.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.errors import NoResultError, UsageError


def register(group: click.Group) -> None:
    """Attach the cash report to the report group."""
    group.add_command(cash_command)


CASH_DAY_BOARD = Board(
    build=lambda row: {
        "day": row.day,
        "receipts": row.receipts,
        "received": row.received.render(),
        "refunds": row.refunds,
        "refunded": row.refunded.render(),
        "net": row.net.render(),
    },
    columns=(
        ("DAY", "day"),
        ("RECEIPTS", "receipts"),
        ("TAKEN", "received"),
        ("REFUNDS", "refunds"),
        ("GIVEN BACK", "refunded"),
        ("NET", "net"),
    ),
    empty="no money moved in that window",
)

CASH_WEEK_BOARD = Board(
    build=lambda row: {
        "week": row.week,
        "receipts": row.receipts,
        "received": row.received.render(),
        "refunds": row.refunds,
        "refunded": row.refunded.render(),
        "net": row.net.render(),
    },
    columns=(
        ("WEEK", "week"),
        ("RECEIPTS", "receipts"),
        ("TAKEN", "received"),
        ("REFUNDS", "refunds"),
        ("GIVEN BACK", "refunded"),
        ("NET", "net"),
    ),
    empty="no money moved in that window",
)

CASH_CUSTOMER_BOARD = Board(
    build=lambda row: {
        "month": row.month,
        "customer": row.customer_code,
        "receipts": row.receipts,
        "received": row.received.render(),
        "refunded": row.refunded.render(),
        "net": row.net.render(),
    },
    columns=(
        ("MONTH", "month"),
        ("CUSTOMER", "customer"),
        ("RECEIPTS", "receipts"),
        ("TAKEN", "received"),
        ("GIVEN BACK", "refunded"),
        ("NET", "net"),
    ),
    empty="no money moved in that window",
)

CASH_SITE_BOARD = Board(
    build=lambda row: {
        "month": row.month,
        "customer": row.customer_code,
        "site": row.site_code,
        "name": row.site_name,
        "receipts": row.receipts,
        "received": row.received.render(),
        "refunds": row.refunds,
        "refunded": row.refunded.render(),
        "net": row.net.render(),
    },
    columns=(
        ("MONTH", "month"),
        ("CUSTOMER", "customer"),
        ("SITE", "site"),
        ("NAME", "name"),
        ("RECEIPTS", "receipts"),
        ("TAKEN", "received"),
        ("GIVEN BACK", "refunded"),
        ("NET", "net"),
    ),
    empty="no money moved in that window",
)


@click.command("cash")
@click.option(
    "--months",
    default=None,
    type=int,
    help="Only money that moved in the last this many months.",
)
@click.option("--since", "since", default=None, help="Start of the window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the window, exclusive.")
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account per month instead of one line per month.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site per month instead of one line per month.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many accounts, by net cash.",
)
@click.option(
    "--by-day",
    "by_day",
    is_flag=True,
    help="One row per day instead of per month, for counting the till.",
)
@click.option(
    "--by-week",
    "by_week",
    is_flag=True,
    help="One row per week, named by the Monday it starts on.",
)
@click.option(
    "--quarter",
    "by_quarter",
    is_flag=True,
    help="Add the months up into calendar quarters.",
)
@click.option(
    "--by-year",
    "by_year",
    is_flag=True,
    help="Add the months up into calendar years.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def cash_command(
    ctx: click.Context,
    months: int | None,
    since: str | None,
    until: str | None,
    by_customer: bool,
    by_site: bool,
    top: int | None,
    by_day: bool,
    by_week: bool,
    by_quarter: bool,
    by_year: bool,
    as_json: bool,
) -> None:
    """Money actually taken in and given back, month by month.

    A month is named by when the money moved, not by when the bill was issued: a bill
    from January paid in March is March's cash.
    """
    if by_customer and by_site:
        raise UsageError("pick one board: --by-customer or --by-site")
    with runtime_from(ctx) as runtime:
        reports = runtime.reports()
        if by_site:
            sites = reports.cash_by_site(months=months, since=since, until=until, by_week=by_week)
            if top is not None:
                sites = sorted(sites, key=lambda row: -row.received.minor)[: checked_top(top)]
            emit_board(CASH_SITE_BOARD, sites, as_json=as_json)
            return
        if by_customer:
            accounts = reports.cash_by_customer(
                months=months, since=since, until=until, by_week=by_week
            )
            if top is not None:
                accounts = sorted(accounts, key=lambda row: -row.received.minor)[: checked_top(top)]
            emit_board(CASH_CUSTOMER_BOARD, accounts, as_json=as_json)
            return
        if by_day and by_week:
            raise UsageError("one span at a time: --by-day or --by-week")

        if by_day:
            days = reports.cash_by_day(since=since, until=until)
            emit_board(CASH_DAY_BOARD, days, as_json=as_json)
            return
        if by_week:
            weeks = reports.cash_by_week(months=months, since=since, until=until)
            emit_board(CASH_WEEK_BOARD, weeks, as_json=as_json)
            return
        if by_year:
            rows = reports.cash_by_year(months=months, since=since, until=until)
        elif by_quarter:
            rows = reports.cash_by_quarter(months=months, since=since, until=until)
        else:
            rows = reports.cash_by_month(months=months, since=since, until=until)
        totals = reports.cash_totals(months=months, since=since, until=until)
    if as_json:
        emit_json(
            [
                {
                    "month": row.month,
                    "receipts": row.receipts,
                    "received": row.received.render(),
                    "refunds": row.refunds,
                    "refunded": row.refunded.render(),
                    "net": row.net.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MONTH", "RECEIPTS", "TAKEN", "REFUNDS", "GIVEN BACK", "NET"],
            [
                [
                    row.month,
                    str(row.receipts),
                    row.received.render(),
                    str(row.refunds),
                    row.refunded.render(),
                    row.net.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
        click.echo(
            f"{totals.months} month(s): taken {totals.received.render()} "
            f"given back {totals.refunded.render()} net {totals.net.render()}"
        )
    if not rows:
        raise NoResultError("no money moved in that window")
