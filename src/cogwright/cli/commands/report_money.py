"""The money reports: revenue, ageing, open quotations and the margin of a job.

They live apart from the operational reports because they answer a different question -
what the shop earned and what it is owed - and because a module that holds one subject
stays readable.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.commands.report_aging import aging_command
from cogwright.cli.commands.report_overdue import overdue_command
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_money_types import (
    RevenueMonth,
    RevenuePeriod,
)
from cogwright.specs.calendar import cap_window, report_cutoff
from cogwright.specs.errors import NoResultError, UsageError
from cogwright.specs.money import Money


def register(group: click.Group) -> None:
    """Attach the money reports to the report group."""
    for command in (
        revenue_command,
        overdue_command,
        all_command,
        aging_command,
    ):
        group.add_command(command)


SITE_REVENUE_BOARD = Board(
    build=lambda row: {
        "customer": row.customer_code,
        "site": row.site_code,
        "name": row.site_name,
        "invoices": row.invoices,
        "invoiced": row.invoiced.render(),
        "paid": row.paid.render(),
        "outstanding": row.outstanding.render(),
    },
    columns=(
        ("CUSTOMER", "customer"),
        ("SITE", "site"),
        ("NAME", "name"),
        ("INVOICES", "invoices"),
        ("INVOICED", "invoiced"),
        ("PAID", "paid"),
        ("OUTSTANDING", "outstanding"),
    ),
    empty="no invoices in that window",
)


@click.command("revenue")
@click.option("--days", default=90, show_default=True, help="Window to report over.")
@click.option(
    "--as-of",
    "as_of_text",
    default=None,
    help="End the window on this date (YYYY-MM-DD) instead of today.",
)
@click.option(
    "--limit",
    default=None,
    type=int,
    help="Only the biggest this many accounts, by invoiced value.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="One row per month instead of one row per account.",
)
@click.option(
    "--by-quarter",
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
@click.option("--since", "since", default=None, help="Start of the month window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the month window, exclusive.")
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One row per site instead of one row per account.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def revenue_command(
    ctx: click.Context,
    days: int,
    as_of_text: str | None,
    limit: int | None,
    by_month: bool,
    by_quarter: bool,
    by_year: bool,
    by_site: bool,
    since: str | None,
    until: str | None,
    as_json: bool,
) -> None:
    """Invoiced, paid and owed per customer; `--by-quarter` and `--by-year` add the months up.

    The window includes signed corrections and cash on their posting days. Outstanding
    is measured at the end of the window.
    """
    if sum((by_month, by_quarter, by_year)) > 1:
        raise UsageError("one period at a time: --by-month, --by-quarter or --by-year")
    with runtime_from(ctx) as runtime:
        as_of = report_cutoff(as_of_text, runtime.clock.zone)
        if by_month or by_quarter or by_year:
            until = cap_window(until, as_of, runtime.clock.zone)
        reports = runtime.reports()
        if by_month:
            _emit_revenue_months(reports.revenue_by_month(since=since, until=until), as_json)
            return
        if by_quarter:
            _emit_revenue_periods(
                reports.revenue_by_quarter(since=since, until=until), as_json, "QUARTER"
            )
            return
        if by_year:
            _emit_revenue_periods(
                reports.revenue_by_year(since=since, until=until), as_json, "YEAR"
            )
            return
        if by_site:
            sites = reports.revenue_by_site(days=days, as_of=as_of, since=since, until=until)
            if limit is not None:
                sites = sites[: max(limit, 0)]
            emit_board(SITE_REVENUE_BOARD, sites, as_json=as_json)
            return
        rows = reports.revenue_by_customer(days=days, as_of=as_of, since=since, until=until)
        if limit is not None:
            rows = rows[: max(limit, 0)]
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "invoices": row.invoices,
                    "invoiced": row.invoiced.render(),
                    "paid": row.paid.render(),
                    "outstanding": row.outstanding.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "INVOICES", "INVOICED", "PAID", "OUTSTANDING"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.invoices),
                    row.invoiced.render(),
                    row.paid.render(),
                    row.outstanding.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no invoices in that window", days=days)


def _emit_revenue_months(months: list[RevenueMonth], as_json: bool) -> None:
    """One row per month: what was billed, how much of it was tax, and the net."""
    if as_json:
        emit_json(
            [
                {
                    "month": row.month,
                    "invoices": row.invoices,
                    "invoiced": row.invoiced.render(),
                    "tax": row.tax.render(),
                    "net_of_tax": row.net_of_tax.render(),
                }
                for row in months
            ],
            sys.stdout,
        )
    elif months:
        emit_table(
            ["MONTH", "INVOICES", "INVOICED", "TAX", "BEFORE TAX"],
            [
                [
                    row.month,
                    str(row.invoices),
                    row.invoiced.render(),
                    row.tax.render(),
                    row.net_of_tax.render(),
                ]
                for row in months
            ],
            sys.stdout,
        )
    if not months:
        raise NoResultError("no invoices in that window")


def _emit_revenue_periods(
    periods: list[RevenuePeriod], as_json: bool, heading: str = "PERIOD"
) -> None:
    """One row per quarter or year: what was billed, the tax in it, and the net.

    The same three figures as the month report, under the label of the longer stretch, so a
    reader can move between the two views without translating column names.
    """
    if as_json:
        emit_json(
            [
                {
                    "period": row.period,
                    "invoices": row.invoices,
                    "invoiced": row.invoiced.render(),
                    "tax": row.tax.render(),
                    "net_of_tax": row.net_of_tax.render(),
                }
                for row in periods
            ],
            sys.stdout,
        )
    elif periods:
        emit_table(
            [heading, "INVOICES", "INVOICED", "TAX", "BEFORE TAX"],
            [
                [
                    row.period,
                    str(row.invoices),
                    row.invoiced.render(),
                    row.tax.render(),
                    row.net_of_tax.render(),
                ]
                for row in periods
            ],
            sys.stdout,
        )
    if not periods:
        raise NoResultError("no invoices in that window")


@click.command("all")
@click.option("--json", "as_json", is_flag=True, help="Emit every report as one JSON document.")
@click.pass_context
def all_command(ctx: click.Context, as_json: bool) -> None:
    """Every report in one document."""
    with runtime_from(ctx) as runtime:
        reports = runtime.reports()
        payload = reports.to_json()
        currency = reports.currency
    if as_json:
        emit_json(payload, sys.stdout)
        return
    for section, value in payload.items():
        click.echo(_summarise(section, value, currency))


#: The sections whose rows carry money, and the field that holds it. A count alone says a
#: manager nothing about the money, and the written-off sections are the ones where the money
#: is the whole point.
MONEY_SECTIONS = {
    "overdue_invoices": "due",
    "written_off_invoices": "written_off",
    "written_off_totals": "written_off",
    "recovery_totals": "recovered",
    "write_off_net": "net",
}


def _summarise(section: str, value: object, currency: str = "USD") -> str:
    """One line for one section: how many rows, and what they come to when they carry money."""
    if not isinstance(value, list):
        return f"{section}: {value}"
    line = f"{section}: {len(value)} rows"
    field = MONEY_SECTIONS.get(section)
    if field is None or not value:
        return line
    total = sum(Money.parse(str(row[field]), currency).minor for row in value if field in row)
    return f"{line}, {Money(total, currency).render()}"
