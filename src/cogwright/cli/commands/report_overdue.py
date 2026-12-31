"""`cogwright report overdue`: what is late, and who is late with it."""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_money_types_chase import (
    OverdueCustomer,
    OverdueSite,
    OverdueStep,
)
from cogwright.specs.calendar import report_cutoff, shop_date
from cogwright.specs.errors import NoResultError, UsageError
from cogwright.specs.money import Money


@click.command("overdue")
@click.option(
    "--as-of",
    "as_of_text",
    default=None,
    help="Judge what was overdue on this date (YYYY-MM-DD) instead of today.",
)
@click.option(
    "--min-amount",
    "min_amount",
    default=None,
    help="Only bills owing at least this much, so the small ones stay out of the chase.",
)
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of one line per bill.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many accounts, by money owed.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per bill.",
)
@click.option(
    "--by-step",
    "by_step",
    is_flag=True,
    help="One line per rung of the notice ladder, hardest first.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def overdue_command(
    ctx: click.Context,
    as_of_text: str | None,
    min_amount: str | None,
    by_customer: bool,
    by_site: bool,
    by_step: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Invoices past their due date with money still owed; `--by-customer` names who to ring."""
    if sum((by_customer, by_site, by_step)) > 1:
        raise UsageError("pick one: --by-customer, --by-site or --by-step")
    with runtime_from(ctx) as runtime:
        as_of = report_cutoff(as_of_text, runtime.clock.zone)
        reports = runtime.reports()
        if by_site:
            sites = reports.overdue_by_site(as_of=as_of)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                sites = [row for row in sites if row.due.minor >= floor]
            if top is not None:
                sites = sites[: checked_top(top)]
            _emit_overdue_sites(sites, as_json, runtime.clock.zone)
            return
        if by_step:
            _emit_overdue_steps(reports.overdue_by_step(as_of=as_of), as_json)
            return
        if by_customer:
            customers = reports.overdue_by_customer(as_of=as_of)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                customers = [row for row in customers if row.due.minor >= floor]
            if top is not None:
                customers = customers[: checked_top(top)]
            _emit_overdue_customers(customers, as_json, runtime.clock.zone)
            return
        rows = reports.overdue_invoices(as_of=as_of)
        if min_amount is not None:
            floor = Money.parse(min_amount, runtime.settings.currency).minor
            rows = [row for row in rows if row.due.minor >= floor]
    if as_json:
        emit_json(
            [{"number": row.number, "due_at": row.due_at, "due": row.due.render()} for row in rows],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["INVOICE", "DUE", "OUTSTANDING"],
            [[row.number, row.due_at, row.due.render()] for row in rows],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing is overdue")


def _emit_overdue_steps(rows: list[OverdueStep], as_json: bool) -> None:
    """One line per rung: how many bills sit on it, what they owe, and the oldest of them."""
    if as_json:
        emit_json(
            [
                {
                    "step": row.step,
                    "invoices": row.invoices,
                    "due": row.due.render(),
                    "oldest_days": row.oldest_days,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["NOTICE", "BILLS", "DUE", "OLDEST DAYS"],
            [[row.step, str(row.invoices), row.due.render(), str(row.oldest_days)] for row in rows],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing is overdue")


def _emit_overdue_sites(rows: list[OverdueSite], as_json: bool, zone: str = "UTC") -> None:
    """One line per site: the account, the address, how many bills and how much is late.

    The oldest due date is printed in full because it decides whether the call is a reminder
    or a final notice, and the account total cannot say which address has been sitting on it.
    """
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "invoices": row.invoices,
                    "due": row.due.render(),
                    "oldest_due_at": row.oldest_due_at,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "BILLS", "DUE", "OLDEST"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    str(row.invoices),
                    row.due.render(),
                    shop_date(row.oldest_due_at, zone),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing is overdue")


def _emit_overdue_customers(rows: list[OverdueCustomer], as_json: bool, zone: str = "UTC") -> None:
    """One line per account: how many bills are late, how much they come to, and since when.

    The oldest due date is printed in full because "how long has this been going on" is the
    question that decides whether a call is polite or final.
    """
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "name": row.customer_name,
                    "invoices": row.invoices,
                    "due": row.due.render(),
                    "oldest_due_at": row.oldest_due_at,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "BILLS", "OUTSTANDING", "OLDEST DUE"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.invoices),
                    row.due.render(),
                    shop_date(row.oldest_due_at, zone),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing is overdue")
