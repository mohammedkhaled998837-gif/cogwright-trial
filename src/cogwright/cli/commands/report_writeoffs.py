"""`cogwright report write-offs`: the money the shop gave up on."""

from __future__ import annotations

import sys
from typing import Any

import click

from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_writeoff_types import WriteOffSite
from cogwright.specs.calendar import shop_date
from cogwright.specs.errors import NoResultError
from cogwright.specs.money import Money


def _floor(text: str) -> int:
    """The smallest amount a list should show, in minor units.

    Parsed with the same money parser the amounts are entered with, so "5" and "5.00"
    mean the same thing here as they do on a payment.
    """
    return Money.parse(text, "USD").minor


@click.command("write-offs")
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="Group by account: how many write-offs and how much money.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="Group by site: which address the shop gave up on.",
)
@click.option(
    "--days",
    default=None,
    type=int,
    help="Only decisions taken in the last this many days.",
)
@click.option(
    "--by-age",
    "by_age",
    is_flag=True,
    help="Group by how late the bill was when the shop gave up on it.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="Group by the month the decision was taken in.",
)
@click.option(
    "--by-reason",
    "by_reason",
    is_flag=True,
    help="Group by the reason the shop gave the money up for.",
)
@click.option(
    "--by-year",
    "by_year",
    is_flag=True,
    help="Add the months up into calendar years.",
)
@click.option(
    "--quarter",
    "by_quarter",
    is_flag=True,
    help="Add the months up into calendar quarters.",
)
@click.option(
    "--net",
    "net",
    is_flag=True,
    help="What each account was let off beside what it paid back.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many accounts, by money given up.",
)
@click.option(
    "--since",
    "since",
    default=None,
    help="Start of the window on the decision (YYYY-MM-DD).",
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
    help="Only give-ups of at least this much, for the bill list.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def write_offs_command(
    ctx: click.Context,
    by_customer: bool,
    by_site: bool,
    days: int | None,
    by_age: bool,
    by_month: bool,
    by_reason: bool,
    by_quarter: bool,
    by_year: bool,
    net: bool,
    top: int | None,
    since: str | None,
    until: str | None,
    min_amount: str | None,
    as_json: bool,
) -> None:
    """Money the shop has given up on collecting, bill by bill or account by account."""
    with runtime_from(ctx) as runtime:
        reports = runtime.reports()
        if days is not None:
            since = reports.window_start(since, until, days)
        if net:
            totals = reports.write_off_net(since=since, until=until)
            if as_json:
                emit_json(
                    [
                        {
                            "customer": row.customer_code,
                            "write_offs": row.write_offs,
                            "written_off": row.written_off.render(),
                            "recoveries": row.recoveries,
                            "recovered": row.recovered.render(),
                            "net": row.net.render(),
                        }
                        for row in totals
                    ],
                    sys.stdout,
                )
            elif totals:
                emit_table(
                    ["CUSTOMER", "WRITTEN OFF", "RECOVERED", "NET"],
                    [
                        [
                            row.customer_code,
                            row.written_off.render(),
                            row.recovered.render(),
                            row.net.render(),
                        ]
                        for row in totals
                    ],
                    sys.stdout,
                )
            if not totals:
                raise NoResultError("nothing has been written off")
            return

        if by_reason:
            reasons = reports.write_off_reasons(since=since, until=until)
            if not reasons:
                raise NoResultError("nothing has been written off")
            if as_json:
                emit_json(
                    [
                        {
                            "reason": row.reason,
                            "write_offs": row.write_offs,
                            "written_off": row.written_off.render(),
                        }
                        for row in reasons
                    ],
                    sys.stdout,
                )
            else:
                emit_table(
                    ["REASON", "WRITE-OFFS", "WRITTEN OFF"],
                    [
                        [row.reason, str(row.write_offs), row.written_off.render()]
                        for row in reasons
                    ],
                    sys.stdout,
                )
            return

        if by_month or by_quarter or by_year:
            if by_year:
                months = reports.write_offs_by_year(since=since, until=until)
            elif by_quarter:
                months = reports.write_offs_by_quarter(since=since, until=until)
            else:
                months = reports.write_offs_by_month(since=since, until=until)
            _emit_periods(
                months,
                as_json,
                count_field="write_offs",
                money_field="written_off",
                heading="YEAR" if by_year else ("QUARTER" if by_quarter else "MONTH"),
                empty="nothing has been written off",
            )
            return

        if by_age:
            buckets = reports.written_off_by_age(since=since, until=until)
            if as_json:
                emit_json(
                    [
                        {
                            "bucket": row.bucket,
                            "write_offs": row.write_offs,
                            "written_off": row.written_off.render(),
                        }
                        for row in buckets
                    ],
                    sys.stdout,
                )
            elif buckets:
                emit_table(
                    ["AGE WHEN GIVEN UP", "WRITE-OFFS", "WRITTEN OFF"],
                    [
                        [row.bucket, str(row.write_offs), row.written_off.render()]
                        for row in buckets
                    ],
                    sys.stdout,
                )
            if not buckets:
                raise NoResultError("nothing has been written off")
            return

        if by_site:
            by_place = reports.written_off_by_site(since=since, until=until)
            if min_amount is not None:
                by_place = [row for row in by_place if row.written_off.minor >= _floor(min_amount)]
            if top is not None:
                by_place = by_place[: checked_top(top)]
            _emit_write_off_sites(by_place, as_json, runtime.clock.zone)
            return

        if by_customer:
            by_account = reports.written_off_totals(since=since, until=until)
            if min_amount is not None:
                by_account = [
                    row for row in by_account if row.written_off.minor >= _floor(min_amount)
                ]
            if top is not None:
                by_account = by_account[: checked_top(top)]
            if as_json:
                emit_json(
                    [
                        {
                            "customer": row.customer_code,
                            "write_offs": row.write_offs,
                            "written_off": row.written_off.render(),
                            "last_written_off_at": row.last_written_off_at,
                        }
                        for row in by_account
                    ],
                    sys.stdout,
                )
            elif by_account:
                emit_table(
                    ["CUSTOMER", "WRITE-OFFS", "WRITTEN OFF", "LAST"],
                    [
                        [
                            row.customer_code,
                            str(row.write_offs),
                            row.written_off.render(),
                            row.last_written_off_at,
                        ]
                        for row in by_account
                    ],
                    sys.stdout,
                )
            if not by_account:
                raise NoResultError("nothing has been written off")
            return

        rows = reports.written_offs(since=since, until=until)
        if min_amount is not None:
            rows = [row for row in rows if row.written_off.minor >= _floor(min_amount)]
        if as_json:
            emit_json(
                [
                    {
                        "number": row.number,
                        "customer": row.customer_code,
                        "written_off": row.written_off.render(),
                        "outstanding": row.outstanding.render(),
                    }
                    for row in rows
                ],
                sys.stdout,
            )
        elif rows:
            emit_table(
                ["INVOICE", "CUSTOMER", "WRITTEN OFF", "STILL OWED"],
                [
                    [
                        row.number,
                        row.customer_code,
                        row.written_off.render(),
                        row.outstanding.render(),
                    ]
                    for row in rows
                ],
                sys.stdout,
            )
        if not rows:
            raise NoResultError("nothing has been written off")


def _emit_write_off_sites(rows: list[WriteOffSite], as_json: bool, zone: str = "UTC") -> None:
    """One line per site: the account it belongs to, the decisions and the money given up."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "write_offs": row.write_offs,
                    "written_off": row.written_off.render(),
                    "last_written_off_at": row.last_written_off_at,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "WRITE-OFFS", "WRITTEN OFF", "LAST"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    str(row.write_offs),
                    row.written_off.render(),
                    shop_date(row.last_written_off_at, zone),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing has been written off")


# --- shared emitters ---


def _emit_periods(
    rows: list[Any],
    as_json: bool,
    *,
    count_field: str,
    money_field: str,
    heading: str,
    empty: str,
) -> None:
    """One row per month or quarter, with the count and the money under the heading asked for.

    The write-offs and the recoveries print through here so the two reports cannot drift into
    different column names, and so a quarter reads exactly like a month with a longer label.
    """
    if as_json:
        emit_json(
            [
                {
                    "month": row.month,
                    count_field: getattr(row, count_field),
                    money_field: getattr(row, money_field).render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            [heading, count_field.replace("_", " ").upper(), money_field.replace("_", " ").upper()],
            [
                [
                    row.month,
                    str(getattr(row, count_field)),
                    getattr(row, money_field).render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError(empty)
