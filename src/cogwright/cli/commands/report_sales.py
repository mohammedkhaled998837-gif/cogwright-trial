"""`cogwright report`: what is quoted and what a job earned."""

from __future__ import annotations

import sys

import click

from cogwright.cli.commands.report_quotes import quotes_command
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.errors import NoResultError, UsageError


def register(group: click.Group) -> None:
    """Attach these reports to the report group."""
    for command in (quotes_command, jobs_margin_command):
        group.add_command(command)


@click.command("jobs")
@click.option("--days", default=90, show_default=True, help="How far back to look.")
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of one line per job.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many accounts, by margin.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per job.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="One line per month of work instead of one line per job.",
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
@click.option("--since", "since", default=None, help="Start of the month window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the month window, exclusive.")
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def jobs_margin_command(
    ctx: click.Context,
    days: int,
    by_customer: bool,
    top: int | None,
    by_site: bool,
    by_month: bool,
    by_quarter: bool,
    by_year: bool,
    since: str | None,
    until: str | None,
    as_json: bool,
) -> None:
    """Booked labour and parts per job, and the margin on that work.

    The figures are what has been booked to the job - hours at the rate card and parts
    at their selling price - less what the parts cost. They are not invoiced revenue:
    a job that has been quoted and worked but not billed shows the work here and the
    bill in `report revenue`.
    """
    if (by_month or by_quarter or by_year) and (by_customer or top is not None):
        raise UsageError("the month views cannot be combined with the account view")
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if by_site:
            sites = service.job_margin_by_site(days=days, since=since, until=until)
            if top is not None:
                sites = sites[: checked_top(top)]
            _emit_site_margins(sites, as_json=as_json)
            return
        if by_month or by_quarter or by_year:
            if by_year:
                months = service.job_margin_by_year(since=since, until=until)
            elif by_quarter:
                months = service.job_margin_by_quarter(since=since, until=until)
            else:
                months = service.job_margin_by_month(since=since, until=until)
            _emit_margin_months(months, as_json=as_json)
            return
        if by_customer:
            accounts = service.job_margin_by_customer(days=days, since=since, until=until)
            if top is not None:
                accounts = accounts[: checked_top(top)]
            _emit_customer_margin(accounts, as_json, days)
            return
        rows = service.job_margin(days=days, since=since, until=until)
    if as_json:
        emit_json(
            [
                {
                    "work_order": row.number,
                    "state": row.state,
                    "customer": row.customer_code,
                    "labour": row.labour.render(),
                    "parts": row.parts.render(),
                    "parts_cost": row.parts_cost.render(),
                    "margin": row.margin.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["JOB", "STATE", "CUSTOMER", "LABOUR", "PARTS", "PARTS COST", "MARGIN"],
            [
                [
                    row.number,
                    row.state,
                    row.customer_code,
                    row.labour.render(),
                    row.parts.render(),
                    row.parts_cost.render(),
                    row.margin.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no job was opened in that window", days=days)


from cogwright.cli.commands.report_sales_emit import (  # noqa: E402 - re-exported
    _emit_customer_margin,
    _emit_margin_months,
    _emit_site_margins,
)
