"""The refund report: money that went back out of the till, and why.

A refund is the only movement that takes cash back off a customer, so it is the one an owner
asks about by name. The reason is part of the record, and grouping by it is the only way to
see whether the shop is paying for the same mistake every month.
"""

from __future__ import annotations

import sys
from typing import Any

import click

from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_money_types_close import RefundReasonQuarter, RefundSiteTotal
from cogwright.specs.calendar import shop_date
from cogwright.specs.errors import NoResultError
from cogwright.specs.money import Money


def register(group: click.Group) -> None:
    """Attach the refund report to the report group."""
    group.add_command(refunds_command)


def _emit_refund_months(rows: list[Any], as_json: bool, heading: str = "MONTH") -> None:
    """One row per month or quarter: how many refunds went out, and what they came to.

    The heading is the only thing that changes between the two views, so a reader moving from
    months to quarters is not asked to learn a second set of column names.
    """
    if as_json:
        emit_json(
            [
                {"month": row.month, "refunds": row.refunds, "refunded": row.refunded.render()}
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            [heading, "REFUNDS", "REFUNDED"],
            [[row.month, str(row.refunds), row.refunded.render()] for row in rows],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing has been refunded")


@click.command("refunds")
@click.option("--since", "since", default=None, help="Start of the window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the window, exclusive.")
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="Group by the account the money went back to.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="Group by the month the money went back in.",
)
@click.option(
    "--by-reason",
    "by_reason",
    is_flag=True,
    help="Group by the reason written on each refund.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="Group by the site the refunded bill was for.",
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
    "--min-amount",
    "min_amount",
    default=None,
    help="Only refunds of at least this much.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many accounts, in the per-account view.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def refunds_command(
    ctx: click.Context,
    since: str | None,
    until: str | None,
    by_reason: bool,
    by_customer: bool,
    by_month: bool,
    by_quarter: bool,
    by_year: bool,
    by_site: bool,
    min_amount: str | None,
    top: int | None,
    as_json: bool,
) -> None:
    """Money given back to customers, newest first, or grouped by why it was given."""
    with runtime_from(ctx) as runtime:
        reports = runtime.reports()
        if by_year and not by_month and not by_reason:
            years = reports.refunds_by_year(since=since, until=until)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                years = [row for row in years if row.refunded.minor >= floor]
            _emit_refund_months(years, as_json, "YEAR")
            return
        if by_quarter and not by_month and not by_reason:
            quarters = reports.refunds_by_quarter(since=since, until=until)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                quarters = [row for row in quarters if row.refunded.minor >= floor]
            _emit_refund_months(quarters, as_json, "QUARTER")
            return
        if by_month:
            months = reports.refunds_by_month(since=since, until=until)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                months = [row for row in months if row.refunded.minor >= floor]
            _emit_refund_months(months, as_json)
            return
        if by_site:
            per_site = reports.refunds_by_site(since=since, until=until)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                per_site = [row for row in per_site if row.refunded.minor >= floor]
            if top is not None:
                per_site = per_site[: checked_top(top)]
            _emit_refund_sites(per_site, as_json, runtime.clock.zone)
            return
        if by_customer:
            per_account = reports.refunds_by_customer(since=since, until=until)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                per_account = [row for row in per_account if row.refunded.minor >= floor]
            if top is not None:
                per_account = per_account[: checked_top(top)]
            if as_json:
                emit_json(
                    [
                        {
                            "customer": row.customer_code,
                            "refunds": row.refunds,
                            "refunded": row.refunded.render(),
                            "last_refunded_at": row.last_refunded_at,
                        }
                        for row in per_account
                    ],
                    sys.stdout,
                )
            elif per_account:
                emit_table(
                    ["CUSTOMER", "REFUNDS", "REFUNDED", "LAST"],
                    [
                        [
                            row.customer_code,
                            str(row.refunds),
                            row.refunded.render(),
                            row.last_refunded_at,
                        ]
                        for row in per_account
                    ],
                    sys.stdout,
                )
            if not per_account:
                raise NoResultError("nothing has been refunded")
            return
        if by_reason and by_quarter:
            reasons = reports.refund_reasons_by_quarter(since=since, until=until)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                reasons = [row for row in reasons if row.refunded.minor >= floor]
            _emit_reason_quarters(reasons, as_json)
            return
        if by_reason:
            totals = reports.refunds_by_reason(since=since, until=until)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                totals = [row for row in totals if row.refunded.minor >= floor]
            if as_json:
                emit_json(
                    [
                        {
                            "reason": row.reason,
                            "refunds": row.refunds,
                            "refunded": row.refunded.render(),
                            "last_refunded_at": row.last_refunded_at,
                        }
                        for row in totals
                    ],
                    sys.stdout,
                )
            elif totals:
                emit_table(
                    ["REASON", "REFUNDS", "REFUNDED", "LAST"],
                    [
                        [
                            row.reason,
                            str(row.refunds),
                            row.refunded.render(),
                            row.last_refunded_at,
                        ]
                        for row in totals
                    ],
                    sys.stdout,
                )
            if not totals:
                raise NoResultError("nothing has been refunded")
            return
        rows = reports.refunds(since=since, until=until)
        if min_amount is not None:
            floor = Money.parse(min_amount, runtime.settings.currency).minor
            rows = [row for row in rows if row.amount.minor >= floor]
    if as_json:
        emit_json(
            [
                {
                    "when": row.when,
                    "invoice": row.invoice_number,
                    "customer": row.customer_code,
                    "amount": row.amount.render(),
                    "reason": row.reason,
                    "actor": row.actor,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["WHEN", "INVOICE", "CUSTOMER", "AMOUNT", "REASON", "BY"],
            [
                [
                    shop_date(row.when, runtime.clock.zone),
                    row.invoice_number,
                    row.customer_code,
                    row.amount.render(),
                    row.reason,
                    row.actor,
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing has been refunded")


def _emit_reason_quarters(rows: list[RefundReasonQuarter], as_json: bool) -> None:
    """One row per reason per quarter: what it cost, newest quarter first.

    The reason is the only column that says whether the shop is paying for the same mistake
    again, and the quarter is the stretch it is judged over, so both are printed together.
    """
    if as_json:
        emit_json([row.to_json() for row in rows], sys.stdout)
    elif rows:
        emit_table(
            ["QUARTER", "REASON", "REFUNDS", "REFUNDED"],
            [[row.quarter, row.reason, str(row.refunds), row.refunded.render()] for row in rows],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing has been refunded")


def _emit_refund_sites(rows: list[RefundSiteTotal], as_json: bool, zone: str = "UTC") -> None:
    """One line per site: the account, the address, how many refunds and how much."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "refunds": row.refunds,
                    "refunded": row.refunded.render(),
                    "last_refunded_at": row.last_refunded_at,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "REFUNDS", "REFUNDED", "LAST"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    str(row.refunds),
                    row.refunded.render(),
                    shop_date(row.last_refunded_at, zone),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no money went back in that window")
