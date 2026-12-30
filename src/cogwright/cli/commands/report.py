"""`cogwright report`: the numbers the shop is run on."""

from __future__ import annotations

import sys

import click

from cogwright.cli.commands import (
    report_book,
    report_cash,
    report_credit,
    report_credits,
    report_floor,
    report_forecast,
    report_money,
    report_operations,
    report_quality,
    report_recovery,
    report_refunds,
    report_sales,
    report_stock,
    report_unbilled,
    report_value,
)
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_money_types_close import TaxCustomer, TaxPeriod, TaxSite
from cogwright.specs.errors import NoResultError


@click.group("report")
def report_group() -> None:
    """Read the shop's own numbers."""


report_money.register(report_group)
report_cash.register(report_group)
report_credit.register(report_group)
report_credits.register(report_group)
report_recovery.register(report_group)
report_refunds.register(report_group)
report_book.register(report_group)
report_floor.register(report_group)
report_forecast.register(report_group)
report_sales.register(report_group)
report_operations.register(report_group)
report_quality.register(report_group)
report_unbilled.register(report_group)
report_value.register(report_group)
report_stock.register(report_group)


@report_group.command("tax")
@click.option("--days", default=90, show_default=True, help="How far back to look.")
@click.option(
    "--by-period",
    "by_period",
    is_flag=True,
    help="One row per month instead of one figure for the window.",
)
@click.option("--since", "since", default=None, help="Start of the period window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the window, exclusive.")
@click.option("--quarter", "by_quarter", is_flag=True, help="Add the months into quarters.")
@click.option("--by-year", "by_year", is_flag=True, help="Add the months up into calendar years.")
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One row per account instead of one figure for the shop.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One row per site instead of one row per account.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many rows, by net tax charged.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def tax_command(
    ctx: click.Context,
    days: int,
    by_period: bool,
    since: str | None,
    until: str | None,
    by_quarter: bool,
    by_year: bool,
    by_customer: bool,
    by_site: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Tax invoiced, tax credited back, and the net the shop collected.

    Both sides are about the bills issued in the window: tax charged on them, and tax
    credited off them, whenever the credit was written. `--by-period` breaks the same
    figures out month by month, which is how tax is actually filed.
    """
    with runtime_from(ctx) as runtime:
        reports = runtime.reports()
        if by_customer:
            accounts = reports.tax_by_customer(since=since, until=until)
            if top is not None:
                accounts = accounts[: checked_top(top)]
            _emit_tax_customers(accounts, as_json)
            return
        if by_site:
            places = reports.tax_by_site(since=since, until=until)
            if top is not None:
                places = places[: checked_top(top)]
            _emit_tax_sites(places, as_json)
            return
        if by_period or by_quarter or by_year:
            periods = reports.tax_periods(
                since=since, until=until, quarter=by_quarter, year=by_year
            )
            _emit_tax_periods(periods, as_json)
            return
        invoiced, credited, net = reports.tax_collected(days=days)
    if as_json:
        emit_json(
            {
                "invoiced": invoiced.render(),
                "credited": credited.render(),
                "net": net.render(),
            },
            sys.stdout,
        )
        return
    emit_table(
        ["TAX INVOICED", "TAX CREDITED", "NET"],
        [[invoiced.render(), credited.render(), net.render()]],
        sys.stdout,
    )


def _emit_tax_periods(periods: list[TaxPeriod], as_json: bool) -> None:
    """One row per month or quarter: what was charged, what was given back, and the net."""
    if as_json:
        emit_json(
            [
                {
                    "period": row.period,
                    "invoices": row.invoices,
                    "charged": row.charged.render(),
                    "notes": row.notes,
                    "credited": row.credited.render(),
                    "net": row.net.render(),
                }
                for row in periods
            ],
            sys.stdout,
        )
    elif periods:
        emit_table(
            ["PERIOD", "BILLS", "CHARGED", "NOTES", "GIVEN BACK", "NET"],
            [
                [
                    row.period,
                    str(row.invoices),
                    row.charged.render(),
                    str(row.notes),
                    row.credited.render(),
                    row.net.render(),
                ]
                for row in periods
            ],
            sys.stdout,
        )
    if not periods:
        raise NoResultError("no tax was charged in that window")


@report_group.command("crashes")
@click.option("--days", default=30, show_default=True, help="How far back to look.")
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def crashes_command(ctx: click.Context, days: int, as_json: bool) -> None:
    """Unexpected failures recorded by the command line, newest first."""
    with runtime_from(ctx) as runtime:
        crashes = runtime.crashes(days=days)
    if not crashes:
        raise NoResultError("no crashes in that window")
    if as_json:
        emit_json(
            [
                {
                    "reference": crash.id,
                    "command": crash.command,
                    "message": crash.message,
                    "actor": crash.actor,
                    "occurred_at": crash.occurred_at,
                }
                for crash in crashes
            ],
            sys.stdout,
        )
        return
    emit_table(
        ["WHEN", "REFERENCE", "COMMAND", "MESSAGE"],
        [[crash.occurred_at[:19], crash.id, crash.command, crash.message] for crash in crashes],
        sys.stdout,
    )


def _emit_tax_sites(rows: list[TaxSite], as_json: bool) -> None:
    """One row per site: the account, the address, and the tax charged and given back there."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "invoices": row.invoices,
                    "charged": row.charged.render(),
                    "notes": row.notes,
                    "credited": row.credited.render(),
                    "net": row.net.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "BILLS", "CHARGED", "NOTES", "GIVEN BACK", "NET"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    str(row.invoices),
                    row.charged.render(),
                    str(row.notes),
                    row.credited.render(),
                    row.net.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no tax was charged in that window")


def _emit_tax_customers(rows: list[TaxCustomer], as_json: bool) -> None:
    """One row per account: the tax charged on its bills and the tax credited off them.

    Both sides are printed because a customer querying a charge wants the credit that came
    off it on the same line, and the net alone would leave them doing the subtraction.
    """
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "name": row.customer_name,
                    "invoices": row.invoices,
                    "charged": row.charged.render(),
                    "notes": row.notes,
                    "credited": row.credited.render(),
                    "net": row.net.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "BILLS", "CHARGED", "NOTES", "GIVEN BACK", "NET"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.invoices),
                    row.charged.render(),
                    str(row.notes),
                    row.credited.render(),
                    row.net.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no tax was charged in that window")
