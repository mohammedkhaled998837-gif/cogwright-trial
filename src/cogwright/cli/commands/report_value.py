"""`cogwright report`: what a job and a shelf are worth."""

from __future__ import annotations

import sys

import click

from cogwright.cli.commands.report_fleet import (
    accounts_command,
    customers_command,
    fleet_command,
    sites_command,
)
from cogwright.cli.commands.report_parts import parts_command
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_types import ClassMarginRow, ClassStockRow
from cogwright.specs.errors import NoResultError
from cogwright.specs.money import Money


def register(group: click.Group) -> None:
    """Attach these reports to the report group."""
    for command in (
        margin_command,
        stock_command,
        parts_command,
        fleet_command,
        sites_command,
        accounts_command,
        customers_command,
    ):
        group.add_command(command)


@click.command("margin")
@click.option("--days", default=30, show_default=True, help="Window to report over.")
@click.option(
    "--loss-making",
    "loss_making",
    is_flag=True,
    help="Only the parts that were sold below what they cost.",
)
@click.option(
    "--by-class",
    "by_class",
    is_flag=True,
    help="Add the parts up by class instead of one line per part.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many classes, by margin.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def margin_command(
    ctx: click.Context,
    days: int,
    loss_making: bool,
    by_class: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Parts revenue, cost and margin per part or per class, plus the labour that was charged."""
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if by_class:
            classes = service.margin_by_class(days=days)
            if loss_making:
                classes = [row for row in classes if row.margin.minor < 0]
            if top is not None:
                classes = classes[: checked_top(top)]
            _emit_class_margin(classes, as_json, loss_making)
            return
        rows = service.parts_margin(days=days)
        if loss_making:
            rows = [row for row in rows if row.margin.minor < 0]
        labour = service.labour_revenue(days=days)
    if as_json:
        emit_json(
            {
                "parts": [
                    {
                        "sku": row.sku,
                        "quantity": row.quantity,
                        "revenue": row.revenue.render(),
                        "cost": row.cost.render(),
                        "margin": row.margin.render(),
                    }
                    for row in rows
                ],
                "labour": {
                    "lines": labour.lines,
                    "hours": labour.hours,
                    "value": labour.value.render(),
                },
            },
            sys.stdout,
        )
        return
    if rows:
        emit_table(
            ["SKU", "NAME", "QTY", "REVENUE", "COST", "MARGIN"],
            [
                [
                    row.sku,
                    row.name,
                    str(row.quantity),
                    row.revenue.render(),
                    row.cost.render(),
                    row.margin.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if labour.lines:
        emit_table(
            ["LABOUR", "VALUE"],
            [
                ["hours charged", f"{labour.hours:.2f}"],
                ["charged value", labour.value.render()],
            ],
            sys.stdout,
        )
    if not rows and not labour.lines:
        raise NoResultError("nothing was charged in that window", days=days)


def _emit_class_margin(
    rows: list[ClassMarginRow], as_json: bool, loss_making: bool = False
) -> None:
    """One line per part class: what it charged, what it cost, and the margin in it.

    The percentage is printed beside the money because a class that earns 40.00 on 400.00 of
    parts is a better use of the shelf than one that earns 40.00 on 4000.00, and the two
    totals alone cannot say which is which.
    """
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
            ["CLASS", "PARTS", "QTY", "REVENUE", "COST", "MARGIN", "MARGIN %"],
            [
                [
                    row.part_class,
                    str(row.parts),
                    str(row.quantity),
                    row.revenue.render(),
                    row.cost.render(),
                    row.margin.render(),
                    f"{row.margin_percent:.1f}",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError(
            "no class lost money in that window"
            if loss_making
            else "no part was fitted in that window"
        )


@click.command("stock")
@click.option(
    "--below-reorder",
    "below_reorder",
    is_flag=True,
    help="Only the parts at or below their reorder point.",
)
@click.option(
    "--by-class",
    "by_class",
    is_flag=True,
    help="One line per part class instead of one line per part.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many classes, by value on the shelf.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def stock_command(
    ctx: click.Context,
    below_reorder: bool,
    by_class: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Shelf value and what is at or below its reorder point; `--by-class` adds it up.

    The shelf value stays the whole shelf even when the rows are filtered: it is a fact
    about the shop, not about the list being printed under it.
    """
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if by_class:
            classes = service.stock_by_class()
            if below_reorder:
                classes = [row for row in classes if row.low_parts > 0]
            if top is not None:
                classes = classes[: checked_top(top)]
            _emit_class_stock(classes, service.stock_value(), as_json, below_reorder)
            return
        rows = service.stock()
        total = service.stock_value()
        if below_reorder:
            rows = [row for row in rows if row.below_reorder]
    if as_json:
        emit_json(
            {
                "value": total.render(),
                "parts": [
                    {
                        "sku": row.sku,
                        "stock_on_hand": row.stock_on_hand,
                        "reorder_point": row.reorder_point,
                        "value": row.value.render(),
                        "below_reorder": row.below_reorder,
                    }
                    for row in rows
                ],
            },
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["SKU", "NAME", "CLASS", "STOCK", "REORDER", "VALUE", "LOW"],
            [
                [
                    row.sku,
                    row.name,
                    row.part_class,
                    str(row.stock_on_hand),
                    str(row.reorder_point),
                    row.value.render(),
                    "yes" if row.below_reorder else "",
                ]
                for row in rows
            ],
            sys.stdout,
        )
        emit_table(["SHELF VALUE", total.render()], [], sys.stdout)
    if not rows:
        raise NoResultError(
            "nothing is below its reorder point" if below_reorder else "the catalogue is empty"
        )


def _emit_class_stock(
    rows: list[ClassStockRow], total: Money, as_json: bool, below_reorder: bool = False
) -> None:
    """One line per part class, with the whole shelf value printed under it.

    The whole-shelf figure is printed again at the foot of the class table so the rows can be
    checked against it at a glance: a class table that did not add up to the shelf value would
    be a report nobody could trust.
    """
    if as_json:
        emit_json(
            {
                "value": total.render(),
                "classes": [
                    {
                        "class": row.part_class,
                        "parts": row.parts,
                        "units": row.units,
                        "value": row.value.render(),
                        "average_unit_cost": row.average_unit_cost.render(),
                        "low_parts": row.low_parts,
                    }
                    for row in rows
                ],
            },
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CLASS", "PARTS", "UNITS", "VALUE", "AVG UNIT", "LOW"],
            [
                [
                    row.part_class,
                    str(row.parts),
                    str(row.units),
                    row.value.render(),
                    row.average_unit_cost.render(),
                    str(row.low_parts),
                ]
                for row in rows
            ],
            sys.stdout,
        )
        emit_table(["SHELF VALUE", total.render()], [], sys.stdout)
    if not rows:
        raise NoResultError(
            "no class has a part below its reorder point"
            if below_reorder
            else "the catalogue is empty"
        )
