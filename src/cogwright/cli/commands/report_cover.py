"""`cogwright report cover`: which parts will run out first, at the rate they are fitted."""

from __future__ import annotations

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import runtime_from
from cogwright.domain.report_types import ClassCover, PartCover
from cogwright.specs.errors import NoResultError, UsageError

MAX_COVER_MONTHS = 120


COVER_BOARD = Board(
    build=lambda row: {
        "sku": row.sku,
        "name": row.name,
        "on_hand": row.on_hand,
        "used": row.used,
        "months": row.months,
        "value": row.value.render(),
        "reorder": row.reorder_point,
    },
    columns=(
        ("SKU", "sku"),
        ("PART", "name"),
        ("ON HAND", "on_hand"),
        ("USED", "used"),
        ("MONTHS", "months"),
        ("VALUE", "value"),
        ("REORDER AT", "reorder"),
    ),
    empty="no part is moving fast enough to run short",
)


@click.command("cover")
@click.option(
    "--days", type=int, default=90, show_default=True, help="The window the use is read over."
)
@click.option(
    "--below",
    "below_months",
    type=float,
    default=2.0,
    show_default=True,
    help="List the parts whose shelf lasts fewer than this many months.",
)
@click.option(
    "--by-class",
    "by_class",
    is_flag=True,
    help="Read the cover per part class instead of per part.",
)
@click.option(
    "--reorder",
    "at_reorder_point",
    is_flag=True,
    help="List the parts at or below their reorder point instead of by months of cover.",
)
@click.option("--top", type=int, default=None, help="Show only the tightest few parts.")
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def cover_command(
    ctx: click.Context,
    days: int,
    below_months: float,
    at_reorder_point: bool,
    by_class: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Which parts will run out first, at the rate they are being fitted."""
    if days < 1:
        raise UsageError("--days must be at least 1", days=days)
    if by_class and at_reorder_point:
        raise UsageError(
            "a reorder point is a part, not a class: pick --by-class or --reorder",
            flags="both",
        )
    if below_months <= 0:
        raise UsageError("--below must be more than zero months", below=below_months)
    if below_months > MAX_COVER_MONTHS:
        raise UsageError(
            "--below is longer than any shelf lasts; that is the whole catalogue",
            below=below_months,
            limit=MAX_COVER_MONTHS,
        )
    with runtime_from(ctx) as runtime:
        if by_class:
            classes: list[ClassCover] = runtime.reports().cover_by_class(days=days)
            if top is not None:
                if top < 1:
                    raise UsageError("--top must be at least 1", top=top)
                classes = classes[:top]
            if not classes:
                raise NoResultError("no part is moving fast enough to run short")
            emit_board(CLASS_COVER_BOARD, classes, as_json=as_json)
            return
        rows: list[PartCover] = runtime.reports().stock_cover(
            days=days, below_months=below_months, at_reorder_point=at_reorder_point
        )
    if top is not None:
        if top < 1:
            raise UsageError("--top must be at least 1", top=top)
        rows = rows[:top]
    if not rows:
        raise NoResultError("no part is moving fast enough to run short")
    emit_board(COVER_BOARD, rows, as_json=as_json)


CLASS_COVER_BOARD = Board(
    build=lambda row: {
        "part_class": row.part_class,
        "parts": row.parts,
        "on_hand": row.on_hand,
        "used": row.used,
        "months": row.months,
    },
    columns=(
        ("CLASS", "part_class"),
        ("PARTS", "parts"),
        ("ON HAND", "on_hand"),
        ("USED", "used"),
        ("MONTHS", "months"),
    ),
    empty="no part is moving fast enough to run short",
)
