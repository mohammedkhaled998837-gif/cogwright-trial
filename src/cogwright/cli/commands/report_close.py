"""`cogwright report close`: what the month closed on, by site and by account."""

from __future__ import annotations

import sys
from typing import Any

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.errors import NoResultError, UsageError
from cogwright.specs.money import Money

CLOSE_SITE_BOARD = Board(
    build=lambda row: {
        "customer": row.customer_code,
        "site": row.site_code,
        "name": row.site_name,
        "bills": row.bills,
        "invoiced": row.invoiced.render(),
        "received": row.received.render(),
        "refunded": row.refunded.render(),
        "written_off": row.written_off.render(),
        "recovered": row.recovered.render(),
        "net": row.net.render(),
    },
    columns=(
        ("CUSTOMER", "customer"),
        ("SITE", "site"),
        ("NAME", "name"),
        ("BILLS", "bills"),
        ("INVOICED", "invoiced"),
        ("TAKEN", "received"),
        ("REFUNDED", "refunded"),
        ("WRITTEN OFF", "written_off"),
        ("RECOVERED", "recovered"),
        ("NET", "net"),
    ),
    empty="nothing happened on any site in that period",
)


CLOSE_PERIOD_BOARD = Board(
    build=lambda row: {
        "period": row.period,
        "bills": row.bills,
        "invoiced": row.invoiced.render(),
        "received": row.received.render(),
        "refunded": row.refunded.render(),
        "written_off": row.written_off.render(),
        "recovered": row.recovered.render(),
        "net": row.net.render(),
    },
    columns=(
        ("QUARTER", "period"),
        ("BILLS", "bills"),
        ("INVOICED", "invoiced"),
        ("TAKEN", "received"),
        ("REFUNDED", "refunded"),
        ("WRITTEN OFF", "written_off"),
        ("RECOVERED", "recovered"),
        ("NET", "net"),
    ),
    empty="nothing happened in that period",
)


@click.command("close")
@click.option("--since", "since", default=None, help="Start of the period (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the period, exclusive.")
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of one line per figure.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per figure.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="One line per month instead of one line per figure.",
)
@click.option(
    "--by-year",
    "by_year",
    is_flag=True,
    help="One line per calendar year, added up from its months.",
)
@click.option(
    "--by-quarter",
    "by_quarter",
    is_flag=True,
    help="One line per calendar quarter, added up from its months.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the period as JSON.")
@click.pass_context
def close_command(
    ctx: click.Context,
    since: str | None,
    until: str | None,
    by_customer: bool,
    by_site: bool,
    by_month: bool,
    by_quarter: bool,
    by_year: bool,
    as_json: bool,
) -> None:
    """One period in one screen: what was billed, what moved and what was let off.

    Every figure is read from the report that owns it over the same closed window, so a
    month-end pack can be built from one command and cannot disagree with the reports behind
    it. A period with nothing in it prints zeroes rather than a refusal: a month of no trading
    is still a month that has to be closed.
    """
    with runtime_from(ctx) as runtime:
        reports = runtime.reports()
        currency = runtime.settings.currency
        boards = [
            name
            for name, on in (
                ("--by-customer", by_customer),
                ("--by-month", by_month),
                ("--by-quarter", by_quarter),
                ("--by-year", by_year),
                ("--by-site", by_site),
            )
            if on
        ]
        if len(boards) > 1:
            raise UsageError("pick one board: " + " or ".join(boards))
        if by_quarter or by_year:
            periods = (
                reports.close_by_year(since=since, until=until)
                if by_year
                else reports.close_by_quarter(since=since, until=until)
            )
            emit_board(CLOSE_PERIOD_BOARD, periods, as_json=as_json)
            return
        if by_site:
            emit_board(
                CLOSE_SITE_BOARD, reports.close_by_site(since=since, until=until), as_json=as_json
            )
            return
        if by_customer:
            _emit_close_customers(reports, since=since, until=until, as_json=as_json)
            return
        if by_month:
            _emit_close_months(reports, since=since, until=until, as_json=as_json)
            return
        charges = reports.close_charges(since=since, until=until)
        zero = (0, Money.zero(currency))
        bills, issued = charges.get("invoice", zero)
        voids, voided = charges.get("void", zero)
        notes, credited = charges.get("credit", zero)
        cash = reports.cash_by_month(since=since, until=until)
        tax = reports.tax_by_customer(since=since, until=until)
        given_up = reports.write_offs_by_month(since=since, until=until)
        back = reports.recoveries_by_month(since=since, until=until)
        refunded = reports.refunds_by_month(since=since, until=until)
    payload: dict[str, str | int] = {
        "bills": bills,
        "issued": issued.render(),
        "voids": voids,
        "voided": voided.render(),
        "credits": notes,
        "credited": credited.render(),
        "invoiced": (issued - voided - credited).render(),
        "received": Money(sum(row.received.minor for row in cash), currency).render(),
        "refunded": Money(sum(row.refunded.minor for row in refunded), currency).render(),
        "tax_charged": Money(sum(row.charged.minor for row in tax), currency).render(),
        "tax_credited": Money(sum(row.credited.minor for row in tax), currency).render(),
        "write_offs": sum(row.write_offs for row in given_up),
        "written_off": Money(sum(row.written_off.minor for row in given_up), currency).render(),
        "recoveries": sum(row.recoveries for row in back),
        "recovered": Money(sum(row.recovered.minor for row in back), currency).render(),
    }
    if as_json:
        emit_json(payload, sys.stdout)
        return
    emit_table(
        ["LINE", "FIGURE"],
        [
            ["bills issued", f"{bills}, {issued.render()}"],
            ["bills voided", f"{voids}, {voided.render()}"],
            ["credit notes", f"{notes}, {credited.render()}"],
            ["net billed", str(payload["invoiced"])],
            ["cash taken", str(payload["received"])],
            ["refunded", str(payload["refunded"])],
            ["tax charged", str(payload["tax_charged"])],
            ["tax credited", str(payload["tax_credited"])],
            ["written off", f"{payload['write_offs']}, {payload['written_off']}"],
            ["recovered", f"{payload['recoveries']}, {payload['recovered']}"],
        ],
        sys.stdout,
    )


def _emit_close_months(
    reports: Any, *, since: str | None, until: str | None, as_json: bool
) -> None:
    """One line per month: what was billed, taken, given back, let off and recovered.

    A shop closes a month, not a year, so the figures are printed month by month rather than
    summed. The net is what the month left behind, and a month where the shop only gave money
    back still prints, because that month has to be closed too.
    """
    months = reports.close_by_month(since=since, until=until)
    rows = [
        {
            "month": row.month,
            "bills": row.bills,
            "invoiced": row.invoiced.render(),
            "received": row.received.render(),
            "refunds": row.refunds,
            "refunded": row.refunded.render(),
            "write_offs": row.write_offs,
            "written_off": row.written_off.render(),
            "recoveries": row.recoveries,
            "recovered": row.recovered.render(),
            "net": row.net.render(),
        }
        for row in months
    ]
    if as_json:
        emit_json(rows, sys.stdout)
    elif rows:
        emit_table(
            ["MONTH", "BILLS", "INVOICED", "TAKEN", "REFUNDED", "WRITTEN OFF", "RECOVERED", "NET"],
            [
                [
                    row["month"],
                    str(row["bills"]),
                    str(row["invoiced"]),
                    str(row["received"]),
                    str(row["refunded"]),
                    str(row["written_off"]),
                    str(row["recovered"]),
                    str(row["net"]),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing happened in that period")


def _emit_close_customers(
    reports: Any, *, since: str | None, until: str | None, as_json: bool
) -> None:
    """One line per account: what it was billed, what it paid, what it was let off.

    The three sides are read from the revenue report and the book, over the same window, so
    an account's line adds up to the shop's figures. An account that only appears on one side
    - billed nothing but paid something - still prints, because a payment against an old bill
    is a fact about the period it was paid in.
    """
    billed = {
        row.customer_code: row
        for row in reports.revenue_by_customer(days=None, since=since, until=until)
    }
    book = {row.customer_code: row for row in reports.book_by_customer(since=since, until=until)}
    received: dict[str, int] = {}
    refunded: dict[str, int] = {}
    for row in reports.cash_by_customer(since=since, until=until):
        code = row.customer_code
        received[code] = received.get(code, 0) + row.received.minor
        refunded[code] = refunded.get(code, 0) + row.refunded.minor
    codes = sorted(set(billed) | set(book) | set(received))
    zero = Money.zero(reports.currency)
    rows = [
        {
            "customer": code,
            "invoices": billed[code].invoices if code in billed else 0,
            "invoiced": (billed[code].invoiced if code in billed else zero).render(),
            "received": Money(received.get(code, 0), reports.currency).render(),
            "refunded": Money(refunded.get(code, 0), reports.currency).render(),
            "written_off": (book[code].written_off if code in book else zero).render(),
            "recovered": (book[code].recovered if code in book else zero).render(),
        }
        for code in codes
    ]
    if as_json:
        emit_json(rows, sys.stdout)
    elif rows:
        emit_table(
            ["CUSTOMER", "BILLS", "INVOICED", "RECEIVED", "REFUNDED", "WRITTEN OFF", "RECOVERED"],
            [
                [
                    str(row["customer"]),
                    str(row["invoices"]),
                    str(row["invoiced"]),
                    str(row["received"]),
                    str(row["refunded"]),
                    str(row["written_off"]),
                    str(row["recovered"]),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("nothing happened on any account in that period")
