"""The write-off and recovery reports: money given up on, and money that came back.

Kept together because they are two halves of one decision: what the shop stopped chasing and
what turned up afterwards anyway. The difference between them is the whole reason both are
reported rather than netted into one figure.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.commands.report_chases import chases_command
from cogwright.cli.commands.report_writeoffs import (
    _emit_periods,
    _floor,
    write_offs_command,
)
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_money_types import (
    RecoverySite,
)
from cogwright.specs.calendar import shop_date
from cogwright.specs.errors import NoResultError


def register(group: click.Group) -> None:
    """Attach the write-off and recovery reports to the report group."""
    group.add_command(write_offs_command)
    group.add_command(recoveries_command)
    group.add_command(chases_command)


@click.command("recoveries")
@click.option(
    "--days",
    default=None,
    type=int,
    help="Only money that arrived in the last this many days.",
)
@click.option(
    "--by-age",
    "by_age",
    is_flag=True,
    help="Group by how late the bill was when the money came back.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="Group by site: which address the money came back from.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="Group by the month the money arrived in.",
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
@click.option(
    "--since",
    "since",
    default=None,
    help="Start of the window on the day the money arrived (YYYY-MM-DD).",
)
@click.option(
    "--until",
    "until",
    default=None,
    help="End of the window, exclusive (YYYY-MM-DD).",
)
@click.option(
    "--min-amount",
    "min_amount",
    default=None,
    help="Only recoveries of at least this much, for the per-account list.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many accounts, by money that came back.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def recoveries_command(
    ctx: click.Context,
    days: int | None,
    by_age: bool,
    by_site: bool,
    by_month: bool,
    by_quarter: bool,
    by_year: bool,
    since: str | None,
    until: str | None,
    min_amount: str | None,
    top: int | None,
    as_json: bool,
) -> None:
    """Money that came back after the shop had given up on it, by account, site or age."""
    with runtime_from(ctx) as runtime:
        reports = runtime.reports()
        if days is not None:
            since = reports.window_start(since, until, days)
        if by_site:
            by_place = reports.recoveries_by_site(since=since, until=until)
            if min_amount is not None:
                by_place = [row for row in by_place if row.recovered.minor >= _floor(min_amount)]
            if top is not None:
                by_place = by_place[: checked_top(top)]
            _emit_recovery_sites(by_place, as_json, runtime.clock.zone)
            return
        if by_age:
            buckets = reports.recovered_by_age(since=since, until=until)
            if as_json:
                emit_json(
                    [
                        {
                            "bucket": row.bucket,
                            "recoveries": row.recoveries,
                            "recovered": row.recovered.render(),
                        }
                        for row in buckets
                    ],
                    sys.stdout,
                )
            elif buckets:
                emit_table(
                    ["AGE WHEN RECOVERED", "RECOVERIES", "RECOVERED"],
                    [[row.bucket, str(row.recoveries), row.recovered.render()] for row in buckets],
                    sys.stdout,
                )
            if not buckets:
                raise NoResultError("nothing has been recovered")
            return
        if by_month or by_quarter or by_year:
            if by_year:
                months = reports.recoveries_by_year(since=since, until=until)
            elif by_quarter:
                months = reports.recoveries_by_quarter(since=since, until=until)
            else:
                months = reports.recoveries_by_month(since=since, until=until)
            if min_amount is not None:
                months = [row for row in months if row.recovered.minor >= _floor(min_amount)]
            _emit_periods(
                months,
                as_json,
                count_field="recoveries",
                money_field="recovered",
                heading="YEAR" if by_year else ("QUARTER" if by_quarter else "MONTH"),
                empty="nothing has been recovered",
            )
            return
        rows = reports.recovery_totals(since=since, until=until)
        if min_amount is not None:
            rows = [row for row in rows if row.recovered.minor >= _floor(min_amount)]
        if top is not None:
            rows = rows[: checked_top(top)]
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "recoveries": row.recoveries,
                    "recovered": row.recovered.render(),
                    "last_recovered_at": row.last_recovered_at,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "RECOVERIES", "RECOVERED", "LAST"],
            [
                [
                    row.customer_code,
                    str(row.recoveries),
                    row.recovered.render(),
                    row.last_recovered_at,
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing has been recovered")


def _emit_recovery_sites(rows: list[RecoverySite], as_json: bool, zone: str = "UTC") -> None:
    """One line per site: the account, the address, how many recoveries and how much."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "recoveries": row.recoveries,
                    "recovered": row.recovered.render(),
                    "last_recovered_at": row.last_recovered_at,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "RECOVERIES", "RECOVERED", "LAST"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    str(row.recoveries),
                    row.recovered.render(),
                    shop_date(row.last_recovered_at, zone),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing has been recovered")
