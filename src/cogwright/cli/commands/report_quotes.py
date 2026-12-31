"""`cogwright report quotes`: what was quoted, and which of it is about to lapse."""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_money_types_close import QuoteMonth, QuotePeriod
from cogwright.domain.report_types_stock import CustomerQuotes
from cogwright.specs.errors import NoResultError, UsageError
from cogwright.specs.money import Money

QUOTE_SITE_BOARD = Board(
    build=lambda row: {
        "customer": row.customer_code,
        "site": row.site_code,
        "name": row.site_name,
        "quotations": row.quotations,
        "value": row.value.render(),
        "soonest_expires_at": row.soonest_expires_at,
    },
    columns=(
        ("CUSTOMER", "customer"),
        ("SITE", "site"),
        ("NAME", "name"),
        ("QUOTES", "quotations"),
        ("VALUE", "value"),
        ("EXPIRES", "soonest_expires_at"),
    ),
    empty="no quotation is waiting on a decision",
)


@click.command("quotes")
@click.option(
    "--days",
    type=int,
    default=None,
    help="Only quotations that lapse inside this many days.",
)
@click.option(
    "--min-amount",
    "min_amount",
    default=None,
    help="Only quotations worth at least this much.",
)
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of one line per quotation.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many accounts, by quoted value.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per quotation.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="One line per month of quotations instead of the ones still open.",
)
@click.option(
    "--by-quarter",
    "by_quarter",
    is_flag=True,
    help="One line per calendar quarter of pricing, from the months behind it.",
)
@click.option(
    "--by-year",
    "by_year",
    is_flag=True,
    help="One line per calendar year of pricing, from the months behind it.",
)
@click.option("--since", "since", default=None, help="Start of the month window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the month window, exclusive.")
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def quotes_command(
    ctx: click.Context,
    days: int | None,
    min_amount: str | None,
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
    """Quotations still waiting on a decision, soonest expiry first."""
    reads_months = by_month or by_quarter or by_year
    if reads_months and (
        by_customer or days is not None or min_amount is not None or top is not None
    ):
        raise UsageError("the month views cannot be combined with the open list")
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if by_site:
            places = service.open_quotations_by_site(days=days, since=since, until=until)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                places = [row for row in places if row.value.minor >= floor]
            if top is not None:
                places = places[: checked_top(top)]
            emit_board(QUOTE_SITE_BOARD, places, as_json=as_json)
            return
        if by_quarter or by_year:
            periods = (
                service.quotations_by_quarter(since=since, until=until)
                if by_quarter
                else service.quotations_by_year(since=since, until=until)
            )
            _emit_quote_periods(periods, as_json=as_json)
            return
        if by_month:
            _emit_quote_months(
                service.quotations_by_month(since=since, until=until), as_json=as_json
            )
            return
        if by_customer:
            accounts = service.open_quotations_by_customer(days=days, since=since, until=until)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                accounts = [row for row in accounts if row.value.minor >= floor]
            if top is not None:
                accounts = accounts[: checked_top(top)]
            _emit_quote_customers(accounts, as_json)
            return
        rows = service.open_quotations(days=days, since=since, until=until)
        if min_amount is not None:
            floor = Money.parse(min_amount, runtime.settings.currency).minor
            rows = [row for row in rows if row.total.minor >= floor]
    if as_json:
        emit_json(
            [
                {
                    "work_order": row.work_order,
                    "revision": row.revision,
                    "state": row.state,
                    "customer": row.customer_code,
                    "total": row.total.render(),
                    "expires_at": row.expires_at,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["JOB", "REV", "STATE", "CUSTOMER", "TOTAL", "EXPIRES"],
            [
                [
                    row.work_order,
                    str(row.revision),
                    row.state,
                    row.customer_code,
                    row.total.render(),
                    row.expires_at[:10],
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no quotation is waiting on a decision", days=days)


def _emit_quote_periods(rows: list[QuotePeriod], *, as_json: bool) -> None:
    """One line per stretch of pricing: what went out, what came back, and the win rate."""
    if as_json:
        emit_json(
            [
                {
                    "period": row.period,
                    "quotations": row.quotations,
                    "quoted": row.quoted.render(),
                    "accepted": row.accepted,
                    "won": row.won.render(),
                    "declined": row.declined,
                    "win_rate": round(row.win_rate, 4),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["PERIOD", "QUOTES", "PRICED", "ACCEPTED", "WON", "DECLINED", "WIN RATE"],
            [
                [
                    row.period,
                    str(row.quotations),
                    row.quoted.render(),
                    str(row.accepted),
                    row.won.render(),
                    str(row.declined),
                    f"{row.win_rate:.0%}",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no quotations were raised in that window")


def _emit_quote_months(rows: list[QuoteMonth], *, as_json: bool) -> None:
    """One line per month of pricing: what went out, what came back, and the win rate.

    The win rate counts only the quotations that were decided, because a quote still waiting
    is not a loss. The won figure is printed beside it so a month of small wins cannot hide
    behind a good percentage.
    """
    if as_json:
        emit_json(
            [
                {
                    "month": row.month,
                    "quotations": row.quotations,
                    "quoted": row.quoted.render(),
                    "accepted": row.accepted,
                    "won": row.won.render(),
                    "declined": row.declined,
                    "win_rate": round(row.win_rate, 4),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MONTH", "QUOTES", "PRICED", "ACCEPTED", "WON", "DECLINED", "WIN RATE"],
            [
                [
                    row.month,
                    str(row.quotations),
                    row.quoted.render(),
                    str(row.accepted),
                    row.won.render(),
                    str(row.declined),
                    f"{row.win_rate * 100:.0f}%",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no quotation was raised in that window")


def _emit_quote_customers(rows: list[CustomerQuotes], as_json: bool) -> None:
    """One line per account: how many quotations are waiting, what they are worth, until when.

    The soonest expiry is the one to mention on the call, so it is printed; an account whose
    quotes carry no expiry at all leaves the column blank rather than showing a fake date.
    """
    if as_json:
        emit_json([row.to_json() for row in rows], sys.stdout)
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "QUOTES", "VALUE", "SOONEST EXPIRY"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.quotations),
                    row.value.render(),
                    row.soonest_expires_at[:10],
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no quotation is waiting on a decision")
