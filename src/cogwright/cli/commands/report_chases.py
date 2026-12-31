"""`cogwright report chases`: the notices that went out, and who they went to."""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_money_types_chase import ChaseCustomer, ChaseSite
from cogwright.specs.calendar import shop_date
from cogwright.specs.errors import NoResultError, UsageError

CHASE_PERIOD_BOARD = Board(
    build=lambda row: {
        "period": row.period,
        "notices": row.notices,
        "invoices": row.invoices,
        "chased": row.chased.render(),
    },
    columns=(
        ("QUARTER", "period"),
        ("NOTICES", "notices"),
        ("BILLS", "invoices"),
        ("CHASED", "chased"),
    ),
    empty="no notices were sent in that window",
)


@click.command("chases")
@click.option("--since", "since", default=None, help="Start of the window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the window, exclusive.")
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of one line per month.",
)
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
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the most-chased this many accounts, in the per-account view.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def chases_command(
    ctx: click.Context,
    since: str | None,
    until: str | None,
    by_customer: bool,
    by_site: bool,
    by_quarter: bool,
    by_year: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """How much chasing the shop did each month, or per account, and about how much money."""
    if by_customer and by_site:
        raise UsageError("pick one board: --by-customer or --by-site")
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if by_quarter:
            emit_board(
                CHASE_PERIOD_BOARD,
                service.chases_by_quarter(since=since, until=until),
                as_json=as_json,
            )
            return
        if by_year:
            emit_board(
                CHASE_PERIOD_BOARD,
                service.chases_by_year(since=since, until=until),
                as_json=as_json,
            )
            return
        if by_site:
            sites = service.chases_by_site(since=since, until=until)
            if top is not None:
                sites = sites[: checked_top(top)]
            _emit_chase_sites(sites, as_json, runtime.clock.zone)
            return
        if by_customer:
            accounts = service.chases_by_customer(since=since, until=until)
            if top is not None:
                accounts = accounts[: checked_top(top)]
            _emit_chase_customers(accounts, as_json, runtime.clock.zone)
            return
        months = service.collections_by_month(since=since, until=until)
    if as_json:
        emit_json(
            [
                {
                    "month": row.month,
                    "notices": row.notices,
                    "invoices": row.invoices,
                    "chased": row.chased.render(),
                }
                for row in months
            ],
            sys.stdout,
        )
    elif months:
        emit_table(
            ["MONTH", "NOTICES", "BILLS", "CHASED"],
            [
                [row.month, str(row.notices), str(row.invoices), row.chased.render()]
                for row in months
            ],
            sys.stdout,
        )
    if not months:
        raise NoResultError("no notices were sent in that window")


def _emit_chase_customers(rows: list[ChaseCustomer], as_json: bool, zone: str = "UTC") -> None:
    """One line per account: notices sent, bills they went out about, and the last one.

    The bill count is printed beside the notice count because three notices about one bill and
    three notices about three bills are different stories, and the notice count alone tells
    them the same way.
    """
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "name": row.customer_name,
                    "notices": row.notices,
                    "invoices": row.invoices,
                    "chased": row.chased.render(),
                    "last_chased_at": row.last_chased_at,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "NOTICES", "BILLS", "CHASED", "LAST"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.notices),
                    str(row.invoices),
                    row.chased.render(),
                    shop_date(row.last_chased_at, zone),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no notices were sent in that window")


def _emit_chase_sites(rows: list[ChaseSite], as_json: bool, zone: str = "UTC") -> None:
    """One line per site: notices sent, the bills they were about, and when the last went."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "notices": row.notices,
                    "invoices": row.invoices,
                    "chased": row.chased.render(),
                    "last_chased_at": row.last_chased_at,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "NOTICES", "BILLS", "CHASED", "LAST"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    str(row.notices),
                    str(row.invoices),
                    row.chased.render(),
                    shop_date(row.last_chased_at, zone),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no notices were sent in that window")
