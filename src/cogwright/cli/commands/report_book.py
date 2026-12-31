"""The money book: what the shop is owed, what it gave up and what came back.

One screen an operator can open at the start of a day. Kept apart from the money reports
because it is the only one that reads the position as it stood on a past date, and that
arithmetic - rebuilding a balance from the movements dated up to that moment - deserves a
file where it can be read in one sitting.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.commands.report_close import close_command
from cogwright.cli.commands.report_morning import morning_command, week_command
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_money_types import BookMonth, BookSiteRow
from cogwright.specs.calendar import cap_window, report_cutoff
from cogwright.specs.errors import NoResultError
from cogwright.specs.money import Money


def register(group: click.Group) -> None:
    """Attach the book and the morning screen to the report group."""
    group.add_command(book_command)
    group.add_command(morning_command)
    group.add_command(week_command)
    group.add_command(close_command)


BOOK_PERIOD_BOARD = Board(
    build=lambda row: {
        "period": row.period,
        "write_offs": row.write_offs,
        "written_off": row.written_off.render(),
        "recoveries": row.recoveries,
        "recovered": row.recovered.render(),
        "net": row.net.render(),
    },
    columns=(
        ("QUARTER", "period"),
        ("WRITE-OFFS", "write_offs"),
        ("WRITTEN OFF", "written_off"),
        ("RECOVERIES", "recoveries"),
        ("RECOVERED", "recovered"),
        ("NET", "net"),
    ),
    empty="the book is empty",
)


@click.command("book")
@click.option(
    "--days",
    default=None,
    type=int,
    help="Window for the movements, counted back from today.",
)
@click.option("--since", "since", default=None, help="Start of the window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the window, exclusive.")
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of one summary.",
)
@click.option(
    "--as-of",
    "as_of_text",
    default=None,
    help="Read the position as it stood on this date (YYYY-MM-DD).",
)
@click.option(
    "--min-amount",
    "min_amount",
    default=None,
    help="Only accounts whose line adds up to at least this much, for the per-account view.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="One line per month of decisions and recoveries instead of one summary.",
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
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per figure.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many accounts, by what they cost the shop.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the summary as JSON.")
@click.pass_context
def book_command(
    ctx: click.Context,
    days: int | None,
    since: str | None,
    until: str | None,
    by_customer: bool,
    by_site: bool,
    min_amount: str | None,
    by_month: bool,
    by_quarter: bool,
    by_year: bool,
    top: int | None,
    as_of_text: str | None,
    as_json: bool,
) -> None:
    """The money book in one screen: owed now, given up and recovered in a window."""
    with runtime_from(ctx) as runtime:
        as_of = report_cutoff(as_of_text, runtime.clock.zone)
        until = cap_window(until, as_of, runtime.clock.zone)
        reports = runtime.reports()
        if days is not None:
            since = reports.window_start(since, until, days)
        if by_month:
            _emit_book_months(reports.book_by_month(since=since, until=until), as_json)
            return
        if by_quarter or by_year:
            periods = (
                reports.book_by_year(since=since, until=until)
                if by_year
                else reports.book_by_quarter(since=since, until=until)
            )
            emit_board(BOOK_PERIOD_BOARD, periods, as_json=as_json)
            return
        if by_site:
            places = reports.book_by_site(since=since, until=until, as_of=as_of)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                places = [
                    row for row in places if row.outstanding.minor + row.written_off.minor >= floor
                ]
            if top is not None:
                places = places[: checked_top(top)]
            _emit_book_sites(places, as_json=as_json)
            return
        if by_customer:
            lines = reports.book_by_customer(since=since, until=until)
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                lines = [
                    row for row in lines if row.outstanding.minor + row.written_off.minor >= floor
                ]
            if top is not None:
                lines = lines[: checked_top(top)]
            if as_json:
                emit_json(
                    [
                        {
                            "customer": row.customer_code,
                            "invoices": row.invoices,
                            "outstanding": row.outstanding.render(),
                            "write_offs": row.write_offs,
                            "written_off": row.written_off.render(),
                            "recoveries": row.recoveries,
                            "recovered": row.recovered.render(),
                            "net": row.net.render(),
                        }
                        for row in lines
                    ],
                    sys.stdout,
                )
            elif lines:
                emit_table(
                    ["CUSTOMER", "OWED", "WRITTEN OFF", "RECOVERED", "NET"],
                    [
                        [
                            row.customer_code,
                            row.outstanding.render(),
                            row.written_off.render(),
                            row.recovered.render(),
                            row.net.render(),
                        ]
                        for row in lines
                    ],
                    sys.stdout,
                )
            if not lines:
                raise NoResultError("the book is empty")
            return
        summary = reports.book(since=since, until=until, as_of=as_of)
    if as_json:
        emit_json(
            {
                "currency": summary.currency,
                "outstanding": summary.outstanding.render(),
                "invoices": summary.invoices,
                "written_off": summary.written_off.render(),
                "write_offs": summary.write_offs,
                "recovered": summary.recovered.render(),
                "recoveries": summary.recoveries,
                "net": summary.net.render(),
            },
            sys.stdout,
        )
        return
    emit_table(
        ["FIGURE", "VALUE"],
        [
            ["owed now", f"{summary.currency} {summary.outstanding.render()}"],
            ["invoices still owed", str(summary.invoices)],
            ["written off", f"{summary.currency} {summary.written_off.render()}"],
            ["write-offs", str(summary.write_offs)],
            ["recovered", f"{summary.currency} {summary.recovered.render()}"],
            ["recoveries", str(summary.recoveries)],
            ["net given up", f"{summary.currency} {summary.net.render()}"],
        ],
        sys.stdout,
    )


def _emit_book_months(rows: list[BookMonth], as_json: bool) -> None:
    """One line per month: given up, came back, and what the month cost.

    Both sides print because a net figure alone hides whether the money came back or was
    never collected, and those are different facts about a month.
    """
    if as_json:
        emit_json([row.to_json() for row in rows], sys.stdout)
    elif rows:
        emit_table(
            ["MONTH", "WRITE-OFFS", "GIVEN UP", "RECOVERIES", "CAME BACK", "NET"],
            [
                [
                    row.month,
                    str(row.write_offs),
                    row.written_off.render(),
                    str(row.recoveries),
                    row.recovered.render(),
                    row.net.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing has been written off or recovered in that window")


def _emit_book_sites(rows: list[BookSiteRow], *, as_json: bool) -> None:
    """One line per site: owed today, given up and recovered in the window, and the net."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "invoices": row.invoices,
                    "outstanding": row.outstanding.render(),
                    "write_offs": row.write_offs,
                    "written_off": row.written_off.render(),
                    "recoveries": row.recoveries,
                    "recovered": row.recovered.render(),
                    "net": row.net.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "OWED", "WRITTEN OFF", "RECOVERED", "NET"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    row.outstanding.render(),
                    row.written_off.render(),
                    row.recovered.render(),
                    row.net.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("the book is empty")
