"""`cogwright report aging`: how old the money owed is, by site and by account."""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_money_types import CustomerAgingRow, SiteAgingRow
from cogwright.specs.calendar import report_cutoff
from cogwright.specs.errors import NoResultError, UsageError
from cogwright.specs.money import Money


def _emit_customer_aging(rows: list[CustomerAgingRow], as_json: bool) -> None:
    """One account per line: what it owes in each bucket, and the total."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "name": row.customer_name,
                    "current": row.current.render(),
                    "1-30": row.b1_30.render(),
                    "31-60": row.b31_60.render(),
                    "61-90": row.b61_90.render(),
                    "90+": row.b90_plus.render(),
                    "total": row.total.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "CURRENT", "1-30", "31-60", "61-90", "90+", "TOTAL"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    row.current.render(),
                    row.b1_30.render(),
                    row.b31_60.render(),
                    row.b61_90.render(),
                    row.b90_plus.render(),
                    row.total.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing is owed")


@click.command("aging")
@click.option(
    "--as-of",
    "as_of_text",
    default=None,
    help="Age the bills against this date (YYYY-MM-DD) instead of today.",
)
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of one line per bucket.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per bucket.",
)
@click.option(
    "--min-total",
    "min_total",
    default=None,
    help="Only accounts owing at least this much, in the per-account view.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many accounts, by total owed.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def aging_command(
    ctx: click.Context,
    as_of_text: str | None,
    by_customer: bool,
    by_site: bool,
    min_total: str | None,
    top: int | None,
    as_json: bool,
) -> None:
    """Money owed and money given up on, bucketed by how far past its due date it is."""
    if by_customer and by_site:
        raise UsageError("pick one board: --by-customer or --by-site")
    with runtime_from(ctx) as runtime:
        as_of = report_cutoff(as_of_text, runtime.clock.zone)
        reports = runtime.reports()
        if by_site:
            places = reports.aging_by_site(as_of=as_of)
            if min_total is not None:
                floor = Money.parse(min_total, runtime.settings.currency).minor
                places = [row for row in places if row.total.minor >= floor]
            if top is not None:
                places = places[: checked_top(top)]
            _emit_site_aging(places, as_json)
            return
        if by_customer:
            accounts = reports.aging_by_customer(as_of=as_of)
            if min_total is not None:
                floor = Money.parse(min_total, runtime.settings.currency).minor
                accounts = [row for row in accounts if row.total.minor >= floor]
            if top is not None:
                # The rows already come biggest first, so a cap is the top of that list.
                accounts = accounts[: checked_top(top)]
            _emit_customer_aging(accounts, as_json)
            return
        rows = reports.aging_board(as_of=as_of)
    if as_json:
        emit_json(
            [
                {
                    "bucket": row.bucket,
                    "invoices": row.invoices,
                    "outstanding": row.outstanding.render(),
                    "write_offs": row.write_offs,
                    "written_off": row.written_off.render(),
                    "recoveries": row.recoveries,
                    "recovered": row.recovered.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            [
                "BUCKET",
                "INVOICES",
                "OUTSTANDING",
                "WRITE-OFFS",
                "WRITTEN OFF",
                "RECOVERED",
            ],
            [
                [
                    row.bucket,
                    str(row.invoices),
                    row.outstanding.render(),
                    str(row.write_offs),
                    row.written_off.render(),
                    row.recovered.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no invoice has money outstanding")


def _emit_site_aging(rows: list[SiteAgingRow], as_json: bool) -> None:
    """One line per site: the account, the address, and what it owes in each bucket."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "current": row.current.render(),
                    "1-30": row.b1_30.render(),
                    "31-60": row.b31_60.render(),
                    "61-90": row.b61_90.render(),
                    "90+": row.b90_plus.render(),
                    "total": row.total.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "CURRENT", "1-30", "31-60", "61-90", "90+", "TOTAL"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    row.current.render(),
                    row.b1_30.render(),
                    row.b31_60.render(),
                    row.b61_90.render(),
                    row.b90_plus.render(),
                    row.total.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing is owed")
