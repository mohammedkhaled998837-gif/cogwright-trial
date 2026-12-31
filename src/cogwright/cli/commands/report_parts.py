"""`cogwright report parts`: what the parts on the jobs are worth."""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_types import ClassMarginRow, CustomerParts, PartsMonth
from cogwright.specs.errors import NoResultError, UsageError

PARTS_SITE_BOARD = Board(
    build=lambda row: {
        "customer": row.customer_code,
        "site": row.site_code,
        "name": row.site_name,
        "lines": row.lines,
        "quantity": row.quantity,
        "revenue": row.revenue.render(),
        "cost": row.cost.render(),
        "margin": row.margin.render(),
        "margin_percent": row.margin_percent,
    },
    columns=(
        ("CUSTOMER", "customer"),
        ("SITE", "site"),
        ("NAME", "name"),
        ("LINES", "lines"),
        ("UNITS", "quantity"),
        ("CHARGED", "revenue"),
        ("COST", "cost"),
        ("MARGIN", "margin"),
        ("MARGIN %", "margin_percent"),
    ),
    empty="no part was fitted in that window",
)


PARTS_PERIOD_BOARD = Board(
    build=lambda row: {
        "period": row.period,
        "lines": row.lines,
        "quantity": row.quantity,
        "revenue": row.revenue.render(),
        "cost": row.cost.render(),
        "margin": row.margin.render(),
        "margin_percent": row.margin_percent,
    },
    columns=(
        ("QUARTER", "period"),
        ("LINES", "lines"),
        ("UNITS", "quantity"),
        ("CHARGED", "revenue"),
        ("COST", "cost"),
        ("MARGIN", "margin"),
        ("MARGIN %", "margin_percent"),
    ),
    empty="no part was fitted in that window",
)


@click.command("parts")
@click.option("--days", default=90, show_default=True, help="Window to report over.")
@click.option("--since", "since", default=None, help="Start of the window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the window, exclusive.")
@click.option(
    "--by-class",
    "by_class",
    is_flag=True,
    help="Add the parts up by class instead of one line per month.",
)
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="One line per month the parts left the shelf.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many classes, in the per-class view.",
)
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account the parts were fitted for.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site the parts were fitted at.",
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
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def parts_command(
    ctx: click.Context,
    days: int,
    since: str | None,
    until: str | None,
    by_class: bool,
    by_month: bool,
    by_customer: bool,
    by_site: bool,
    by_quarter: bool,
    by_year: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Parts fitted: what they earned, what they cost, and the margin on them.

    The margin here is a true margin, unlike labour, because every part carries its cost on
    the line it was fitted on. Read by month, it answers whether the shelf is earning more
    than it did; read by class, it answers which kind of part is worth stocking.
    """
    splits = [
        name
        for name, on in (
            ("--by-class", by_class),
            ("--by-month", by_month),
            ("--by-customer", by_customer),
            ("--by-site", by_site),
            ("--by-quarter", by_quarter),
            ("--by-year", by_year),
        )
        if on
    ]
    if len(splits) > 1:
        raise UsageError("pick one split: " + " or ".join(splits))
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if by_quarter or by_year:
            periods = (
                service.parts_margin_by_year(since=since, until=until)
                if by_year
                else service.parts_margin_by_quarter(since=since, until=until)
            )
            if top is not None:
                if top < 1:
                    raise UsageError("--top must be at least 1", top=top)
                periods = periods[:top]
            emit_board(PARTS_PERIOD_BOARD, periods, as_json=as_json)
            return
        if by_site:
            places = service.parts_margin_by_site(since=since, until=until)
            if top is not None:
                if top < 1:
                    raise UsageError("--top must be at least 1", top=top)
                places = places[:top]
            emit_board(PARTS_SITE_BOARD, places, as_json=as_json)
            return
        if by_customer:
            accounts = service.parts_margin_by_customer(since=since, until=until)
            if top is not None:
                if top < 1:
                    raise UsageError("--top must be at least 1", top=top)
                accounts = accounts[:top]
            _emit_parts_customers(accounts, as_json=as_json)
            return
        if by_class:
            classes = service.margin_by_class(days=days, since=since, until=until)
            if top is not None:
                classes = classes[: checked_top(top)]
            _emit_parts_classes(classes, as_json)
            return
        if by_month:
            _emit_parts_months(
                service.parts_margin_by_month(since=since, until=until), as_json=as_json
            )
            return
        rows = service.margin_by_class(days=days, since=since, until=until)
    if top is not None:
        rows = rows[: checked_top(top)]
    _emit_parts_classes(rows, as_json)


def _emit_parts_classes(rows: list[ClassMarginRow], as_json: bool) -> None:
    """One line per part class: how much of it went out, what it earned and what it made."""
    if as_json:
        emit_json(
            [
                {
                    "class": row.part_class,
                    "parts": row.parts,
                    "quantity": row.quantity,
                    "revenue": row.revenue.render(),
                    "cost": row.cost.render(),
                    "margin": row.margin.render(),
                    "margin_percent": row.margin_percent,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CLASS", "PARTS", "UNITS", "CHARGED", "COST", "MARGIN", "MARGIN %"],
            [
                [
                    row.part_class,
                    str(row.parts),
                    str(row.quantity),
                    row.revenue.render(),
                    row.cost.render(),
                    row.margin.render(),
                    f"{row.margin_percent:.1f}%",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no part was fitted in that window")


def _emit_parts_customers(rows: list[CustomerParts], *, as_json: bool) -> None:
    """One line per account: the parts it took, what they earned and what they made."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "name": row.customer_name,
                    "lines": row.lines,
                    "quantity": row.quantity,
                    "revenue": row.revenue.render(),
                    "cost": row.cost.render(),
                    "margin": row.margin.render(),
                    "margin_percent": row.margin_percent,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "LINES", "UNITS", "CHARGED", "COST", "MARGIN", "MARGIN %"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.lines),
                    str(row.quantity),
                    row.revenue.render(),
                    row.cost.render(),
                    row.margin.render(),
                    f"{row.margin_percent:.1f}%",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no part was fitted in that window")


def _emit_parts_months(rows: list[PartsMonth], *, as_json: bool) -> None:
    """One line per month of parts: units, charged, cost and the margin on the month."""
    if as_json:
        emit_json(
            [
                {
                    "month": row.month,
                    "lines": row.lines,
                    "quantity": row.quantity,
                    "revenue": row.revenue.render(),
                    "cost": row.cost.render(),
                    "margin": row.margin.render(),
                    "margin_percent": row.margin_percent,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MONTH", "LINES", "UNITS", "CHARGED", "COST", "MARGIN", "MARGIN %"],
            [
                [
                    row.month,
                    str(row.lines),
                    str(row.quantity),
                    row.revenue.render(),
                    row.cost.render(),
                    row.margin.render(),
                    f"{row.margin_percent:.1f}%",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no part was fitted in that window")
