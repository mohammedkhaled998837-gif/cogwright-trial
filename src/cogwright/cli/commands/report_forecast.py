"""`cogwright report forecast`: the money due to arrive over the next few weeks.

One screen for the question an owner asks on a Monday: what is coming in, and in which week.
A bill is counted in the week it falls due rather than the week it was raised, so the rows line
up with the cash book once the money actually arrives.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import runtime_from
from cogwright.specs.errors import NoResultError

SITE_BOARD = Board(
    build=lambda row: {
        "site": row.site_code,
        "customer": row.customer_code,
        "currency": row.currency,
        "invoices": row.invoices,
        "due": row.due.render(),
    },
    columns=(
        ("SITE", "site"),
        ("ACCOUNT", "customer"),
        ("CURRENCY", "currency"),
        ("INVOICES", "invoices"),
        ("DUE", "due"),
    ),
    empty="nothing is due in that window",
)

ACCOUNT_BOARD = Board(
    build=lambda row: {
        "customer": row.customer_code,
        "name": row.customer_name,
        "currency": row.currency,
        "invoices": row.invoices,
        "due": row.due.render(),
    },
    columns=(
        ("ACCOUNT", "customer"),
        ("NAME", "name"),
        ("CURRENCY", "currency"),
        ("INVOICES", "invoices"),
        ("DUE", "due"),
    ),
    empty="nothing is due in that window",
)

FORECAST_BOARD = Board(
    build=lambda row: {
        "week": row.week,
        "currency": row.currency,
        "invoices": row.invoices,
        "due": row.due.render(),
    },
    columns=(
        ("WEEK OF", "week"),
        ("CURRENCY", "currency"),
        ("INVOICES", "invoices"),
        ("DUE", "due"),
    ),
    empty="nothing is due in that window",
)


def register(group: click.Group) -> None:
    """Attach the forecast to the report group."""
    group.add_command(forecast_command)


@click.command("forecast")
@click.option(
    "--weeks",
    default=8,
    show_default=True,
    help="How many weeks ahead to look, starting this week.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per week.",
)
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of one line per week.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def forecast_command(
    ctx: click.Context, weeks: int, by_site: bool, by_customer: bool, as_json: bool
) -> None:
    """What is due to arrive, week by week, over the next few weeks."""
    with runtime_from(ctx) as runtime:
        reports = runtime.reports()
        if by_site:
            sites = reports.forecast_by_site(weeks=weeks)
            if not sites:
                raise NoResultError("nothing is due in that window")
            emit_board(SITE_BOARD, sites, as_json=as_json)
            return
        if by_customer:
            accounts = reports.forecast_by_customer(weeks=weeks)
            if not accounts:
                raise NoResultError("nothing is due in that window")
            emit_board(ACCOUNT_BOARD, accounts, as_json=as_json)
            return
        rows = reports.forecast(weeks=weeks)
        if not rows:
            raise NoResultError("nothing is due in that window")
        emit_board(FORECAST_BOARD, rows, as_json=as_json)
        if as_json:
            return
        total = sum(row.due.minor for row in rows)
        click.echo(f"due in the next {weeks} weeks: {rows[0].due.currency} {total / 100:.2f}")
        sys.stdout.flush()
