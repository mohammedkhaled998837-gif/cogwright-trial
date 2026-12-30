"""`cogwright catalogue`: the parts themselves."""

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
    for command in (
        part_add_command,
        part_list_command,
        part_show_command,
        part_update_command,
        supersede_command,
        raise_prices_command,
    ):
        group.add_command(command)


@click.command("raise-prices")
@click.option("--percent", required=True, type=int, help="How much to add, as a whole percent.")
@click.option(
    "--class",
    "class_text",
    default=None,
    type=click.Choice(CLASSES),
    help="Only this family of part.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the changed parts as JSON.")
@click.pass_context
def raise_prices_command(
    ctx: click.Context, percent: int, class_text: str | None, as_json: bool
) -> None:
    """Raise every part price by a whole percent, in one transaction."""
    part_class = parse_enum(PartClass, class_text, field="part class") if class_text else None
    with runtime_from(ctx) as runtime:
        raised = runtime.catalogue().raise_prices(
            actor=runtime.settings.actor, percent=percent, part_class=part_class
        )
    if as_json:
        emit_json(
            [{"sku": part.sku, "price": part.unit_price.render()} for part in raised],
            sys.stdout,
        )
        return
    emit_table(
        ["SKU", "PRICE"],
        [[part.sku, part.unit_price.render()] for part in raised],
        sys.stdout,
    )
    click.echo(f"{len(raised)} parts raised by {percent}%")


@click.command("part-add")
@click.option("--sku", required=True, help="Catalogue code, for example BRG-6205.")
@click.option("--name", required=True, help="What the part is.")
@click.option(
    "--class",
    "class_text",
    required=True,
    type=click.Choice(CLASSES),
    help="Which family of part it belongs to.",
)
@click.option("--cost", required=True, help="What the shop pays per unit.")
@click.option("--price", required=True, help="What the customer pays per unit.")
@click.option("--stock", default=0, show_default=True, help="Units on the shelf.")
@click.option("--reorder", default=0, show_default=True, help="Reorder point.")
@click.option("--json", "as_json", is_flag=True, help="Emit the created part as JSON.")
@click.pass_context
def part_add_command(
    ctx: click.Context,
    sku: str,
    name: str,
    class_text: str,
    cost: str,
    price: str,
    stock: int,
    reorder: int,
    as_json: bool,
) -> None:
    """Add a part to the catalogue."""
    with runtime_from(ctx) as runtime:
        currency = runtime.settings.currency
        part = runtime.catalogue().register_part(
            actor=runtime.settings.actor,
            sku=sku,
            name=name,
            part_class=parse_enum(PartClass, class_text, field="class"),
            unit_cost=Money.parse(cost, currency),
            unit_price=Money.parse(price, currency),
            stock_on_hand=stock,
            reorder_point=reorder,
        )
    _emit_part(part, as_json)


@click.command("part-list")
@click.option(
    "--class",
    "class_text",
    default=None,
    type=click.Choice(CLASSES),
    help="Only this family of part.",
)
@click.option("--active", "active_only", is_flag=True, help="Only parts still in use.")
@click.option(
    "--low", "below_reorder", is_flag=True, help="Only parts at or below the reorder point."
)
@click.option("--below-cost", "below_cost", is_flag=True, help="Only parts priced under cost.")
@click.option("--limit", default=100, show_default=True, help="Maximum rows to return.")
@click.option("--json", "as_json", is_flag=True, help="Emit the listing as JSON.")
@click.pass_context
def part_list_command(
    ctx: click.Context,
    class_text: str | None,
    active_only: bool,
    below_reorder: bool,
    below_cost: bool,
    limit: int,
    as_json: bool,
) -> None:
    """List catalogue parts."""
    with runtime_from(ctx) as runtime:
        parts = runtime.catalogue().parts(
            part_class=None
            if class_text is None
            else parse_enum(PartClass, class_text, field="class"),
            active_only=active_only,
            below_reorder_point=below_reorder,
            below_cost=below_cost,
            limit=limit,
        )
    if as_json:
        emit_json([part.to_json() for part in parts], sys.stdout)
    elif parts:
        emit_table(
            ["SKU", "NAME", "CLASS", "COST", "PRICE", "STOCK", "ACTIVE"],
            [
                [
                    p.sku,
                    p.name,
                    p.part_class.value,
                    p.unit_cost.render(),
                    p.unit_price.render(),
                    str(p.stock_on_hand),
                    "yes" if p.is_active else "no",
                ]
                for p in parts
            ],
            sys.stdout,
        )
    if not parts:
        raise NoResultError("no parts match", part_class=class_text)


@click.command("part-show")
@click.argument("sku")
@click.option("--json", "as_json", is_flag=True, help="Emit the part as JSON.")
@click.pass_context
def part_show_command(ctx: click.Context, sku: str, as_json: bool) -> None:
    """Show one part by sku."""
    with runtime_from(ctx) as runtime:
        part = runtime.catalogue().part_by_sku(sku)
    _emit_part(part, as_json)


@click.command("part-update")
@click.argument("sku")
@click.option("--name", default=None, help="New description.")
@click.option("--cost", default=None, help="New unit cost.")
@click.option("--price", default=None, help="New unit price.")
@click.option("--reorder", default=None, type=int, help="New reorder point.")
@click.option("--active/--inactive", "active", default=None, help="Change availability.")
@click.option("--json", "as_json", is_flag=True, help="Emit the updated part as JSON.")
@click.pass_context
def part_update_command(
    ctx: click.Context,
    sku: str,
    name: str | None,
    cost: str | None,
    price: str | None,
    reorder: int | None,
    active: bool | None,
    as_json: bool,
) -> None:
    """Change a part's price, description or availability."""
    with runtime_from(ctx) as runtime:
        currency = runtime.settings.currency
        catalogue = runtime.catalogue()
        part = catalogue.part_by_sku(sku)
        updated = catalogue.update_part(
            part.id,
            actor=runtime.settings.actor,
            name=name,
            unit_cost=None if cost is None else Money.parse(cost, currency),
            unit_price=None if price is None else Money.parse(price, currency),
            reorder_point=reorder,
            is_active=active,
        )
    _emit_part(updated, as_json)


@click.command("supersede")
@click.argument("old_sku")
@click.option("--by", "new_sku", required=True, help="Sku of the part that replaces it.")
@click.option("--json", "as_json", is_flag=True, help="Emit the retired part as JSON.")
@click.pass_context
def supersede_command(ctx: click.Context, old_sku: str, new_sku: str, as_json: bool) -> None:
    """Point an old part at its replacement and deactivate it."""
    with runtime_from(ctx) as runtime:
        updated = runtime.catalogue().supersede(
            actor=runtime.settings.actor, old_sku=old_sku, new_sku=new_sku
        )
    _emit_part(updated, as_json)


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
