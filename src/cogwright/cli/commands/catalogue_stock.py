"""`cogwright catalogue`: stock and the labour rate card."""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.enums import PartClass, RateClass, parse_enum
from cogwright.specs.errors import NoResultError
from cogwright.specs.money import Money
from cogwright.specs.records.catalogue import Part

CLASSES = [member.value for member in PartClass]
RATE_CLASSES = [member.value for member in RateClass]


def register(group: click.Group) -> None:
    """Attach these catalogue commands to the catalogue group."""
    for command in (count_command, stock_command, rate_set_command, rate_list_command):
        group.add_command(command)


@click.command("count")
@click.argument("sku")
@click.option(
    "--counted", required=True, type=int, help="What a physical count found on the shelf."
)
@click.option("--reason", required=True, help="Why the shelf and the count disagree.")
@click.option("--json", "as_json", is_flag=True, help="Emit the part as JSON.")
@click.pass_context
def count_command(ctx: click.Context, sku: str, counted: int, reason: str, as_json: bool) -> None:
    """Set the shelf to a physical count, recording the difference and why."""
    with runtime_from(ctx) as runtime:
        part = runtime.catalogue().count_stock(
            actor=runtime.settings.actor, sku=sku, counted=counted, reason=reason
        )
    if as_json:
        emit_json(part.to_json(), sys.stdout)
        return
    emit_table(
        ["SKU", "ON SHELF", "COUNTED", "VARIANCE"],
        [[part.sku, str(part.stock_on_hand), str(counted), str(counted - part.stock_on_hand)]],
        sys.stdout,
    )


@click.command("stock")
@click.argument("sku")
@click.option(
    "--delta", required=True, type=int, help="Signed movement: positive in, negative out."
)
@click.option("--reason", required=True, help="Why the stock moved.")
@click.option("--json", "as_json", is_flag=True, help="Emit the updated part as JSON.")
@click.pass_context
def stock_command(ctx: click.Context, sku: str, delta: int, reason: str, as_json: bool) -> None:
    """Move stock by a signed quantity."""
    with runtime_from(ctx) as runtime:
        catalogue = runtime.catalogue()
        part = catalogue.part_by_sku(sku)
        updated = catalogue.adjust_stock(
            part.id, actor=runtime.settings.actor, delta=delta, reason=reason
        )
    _emit_part(updated, as_json)


@click.command("rate-set")
@click.option(
    "--class",
    "class_text",
    required=True,
    type=click.Choice(RATE_CLASSES),
    help="Which labour class.",
)
@click.option("--hourly", required=True, help="Hourly rate.")
@click.option(
    "--currency",
    default=None,
    help="Currency the rate is in. Defaults to the configured currency.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the rate as JSON.")
@click.pass_context
def rate_set_command(
    ctx: click.Context, class_text: str, hourly: str, currency: str | None, as_json: bool
) -> None:
    """Set the hourly rate for a labour class, in one currency.

    A rate card holds one rate per class per currency: a shop that bills in pounds and in
    dollars sets both, and each job is charged at the rate in its own currency.
    """
    with runtime_from(ctx) as runtime:
        rate = runtime.catalogue().set_rate(
            actor=runtime.settings.actor,
            rate_class=parse_enum(RateClass, class_text, field="class"),
            hourly_rate=Money.parse(hourly, (currency or runtime.settings.currency).upper()),
        )
    if as_json:
        emit_json(rate.to_json(), sys.stdout)
        return
    emit_table(
        ["CLASS", "HOURLY", "CURRENCY"],
        [[rate.rate_class.value, rate.hourly_rate.render(), rate.currency]],
        sys.stdout,
    )


@click.command("rate-list")
@click.option("--currency", default=None, help="Only rates in this currency.")
@click.option("--json", "as_json", is_flag=True, help="Emit the rate card as JSON.")
@click.pass_context
def rate_list_command(ctx: click.Context, currency: str | None, as_json: bool) -> None:
    """Show the whole rate card."""
    with runtime_from(ctx) as runtime:
        rates = runtime.catalogue().rates(None if currency is None else currency.upper())
    if as_json:
        emit_json([rate.to_json() for rate in rates], sys.stdout)
    elif rates:
        emit_table(
            ["CLASS", "HOURLY", "CURRENCY"],
            [[r.rate_class.value, r.hourly_rate.render(), r.currency] for r in rates],
            sys.stdout,
        )
    if not rates:
        raise NoResultError("no hourly rates are set")


def _emit_part(part: Part, as_json: bool) -> None:
    if as_json:
        emit_json(part.to_json(), sys.stdout)
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["id", part.id],
            ["sku", part.sku],
            ["name", part.name],
            ["class", part.part_class.value],
            ["cost", f"{part.currency} {part.unit_cost.render()}"],
            ["price", f"{part.currency} {part.unit_price.render()}"],
            ["stock", str(part.stock_on_hand)],
            ["reorder point", str(part.reorder_point)],
            ["superseded by", part.superseded_by or ""],
            ["active", "yes" if part.is_active else "no"],
        ],
        sys.stdout,
    )
