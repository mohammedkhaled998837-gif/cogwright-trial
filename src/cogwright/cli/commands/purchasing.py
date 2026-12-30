"""The purchasing commands: suppliers, orders, and the delivery that fills the shelf."""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.enums import PurchaseOrderState, parse_enum
from cogwright.specs.errors import NoResultError, UsageError
from cogwright.specs.records.purchasing import PurchaseOrder

#: The order states a listing may be filtered by.
ORDER_STATES = [member.value for member in PurchaseOrderState]

purchase_group = click.Group(
    "purchase",
    help="Suppliers, the parts ordered from them, and the delivery that fills the shelf.",
)


def register(group: click.Group) -> None:
    """Attach the purchasing commands to the group."""
    for command in (
        supplier_add_command,
        suppliers_command,
        order_command,
        receive_command,
        cancel_command,
        orders_command,
    ):
        group.add_command(command)


@click.command("supplier-add")
@click.option("--code", required=True, help="Short code for the supplier.")
@click.option("--name", required=True, help="Registered name.")
@click.option("--currency", default=None, help="The currency the supplier quotes in.")
@click.option("--notes", default="", help="Anything worth remembering.")
@click.option("--json", "as_json", is_flag=True, help="Emit the supplier as JSON.")
@click.pass_context
def supplier_add_command(
    ctx: click.Context,
    code: str,
    name: str,
    currency: str | None,
    notes: str,
    as_json: bool,
) -> None:
    """Register a supplier the shop buys from."""
    with runtime_from(ctx) as runtime:
        supplier = runtime.purchasing().register_supplier(
            actor=runtime.settings.actor,
            code=code,
            name=name,
            currency=runtime.settings.currency if currency is None else currency,
            notes=notes,
        )
    if as_json:
        emit_json(supplier.to_json(), sys.stdout)
        return
    emit_table(
        ["CODE", "NAME", "CURRENCY"],
        [[supplier.code, supplier.name, supplier.currency]],
        sys.stdout,
    )


@click.command("suppliers")
@click.option("--json", "as_json", is_flag=True, help="Emit the listing as JSON.")
@click.pass_context
def suppliers_command(ctx: click.Context, as_json: bool) -> None:
    """List the suppliers the shop buys from."""
    with runtime_from(ctx) as runtime:
        suppliers = runtime.purchasing().suppliers()
    if not suppliers:
        raise NoResultError("no suppliers registered")
    if as_json:
        emit_json([supplier.to_json() for supplier in suppliers], sys.stdout)
        return
    emit_table(
        ["CODE", "NAME", "CURRENCY", "ACTIVE"],
        [
            [
                supplier.code,
                supplier.name,
                supplier.currency,
                "yes" if supplier.is_active else "no",
            ]
            for supplier in suppliers
        ],
        sys.stdout,
    )


@click.command("order")
@click.option("--supplier", "supplier_code", required=True, help="Supplier code.")
@click.option(
    "--part",
    "parts",
    multiple=True,
    help="A sku and quantity as SKU:QUANTITY. Repeat for each part.",
)
@click.option("--note", default="", help="Anything the supplier should know.")
@click.option("--json", "as_json", is_flag=True, help="Emit the order as JSON.")
@click.pass_context
def order_command(
    ctx: click.Context,
    supplier_code: str,
    parts: tuple[str, ...],
    note: str,
    as_json: bool,
) -> None:
    """Place an order for parts at the catalogue's cost."""
    lines = [_part_line(text) for text in parts]
    with runtime_from(ctx) as runtime:
        order = runtime.purchasing().order(
            actor=runtime.settings.actor,
            supplier_code=supplier_code,
            lines=lines,
            note=note,
        )
    _emit_order(order, as_json)


@click.command("receive")
@click.argument("number")
@click.option("--json", "as_json", is_flag=True, help="Emit the order as JSON.")
@click.pass_context
def receive_command(ctx: click.Context, number: str, as_json: bool) -> None:
    """Take delivery of an order, putting every line on the shelf."""
    with runtime_from(ctx) as runtime:
        order = runtime.purchasing().receive(number, actor=runtime.settings.actor)
    _emit_order(order, as_json)


@click.command("cancel")
@click.argument("number")
@click.option("--json", "as_json", is_flag=True, help="Emit the order as JSON.")
@click.pass_context
def cancel_command(ctx: click.Context, number: str, as_json: bool) -> None:
    """Cancel an order that has not arrived."""
    with runtime_from(ctx) as runtime:
        order = runtime.purchasing().cancel(number, actor=runtime.settings.actor)
    _emit_order(order, as_json)


@click.command("orders")
@click.option(
    "--state",
    "state_text",
    default=None,
    type=click.Choice(ORDER_STATES),
    help="Only orders in this state.",
)
@click.option("--limit", default=100, show_default=True, help="Maximum rows to return.")
@click.option("--json", "as_json", is_flag=True, help="Emit the listing as JSON.")
@click.pass_context
def orders_command(ctx: click.Context, state_text: str | None, limit: int, as_json: bool) -> None:
    """List orders, newest first."""
    with runtime_from(ctx) as runtime:
        orders = runtime.purchasing().orders(
            state=None
            if state_text is None
            else parse_enum(PurchaseOrderState, state_text, field="state"),
            limit=limit,
        )
    if not orders:
        raise NoResultError("no purchase orders")
    if as_json:
        emit_json([order.to_json() for order in orders], sys.stdout)
        return
    emit_table(
        ["NUMBER", "STATE", "ORDERED", "TOTAL", "LINES"],
        [
            [
                order.number,
                order.state.value,
                order.ordered_at[:10],
                order.total.render(),
                str(len(order.lines)),
            ]
            for order in orders
        ],
        sys.stdout,
    )


def _part_line(text: str) -> tuple[str, int]:
    """Read a SKU:QUANTITY pair from the command line."""
    sku, _, quantity_text = text.partition(":")
    if not sku.strip() or not quantity_text.strip():
        raise UsageError("a part is given as SKU:QUANTITY", value=text)
    try:
        quantity = int(quantity_text)
    except ValueError as invalid:
        raise UsageError("the quantity must be a whole number", value=text) from invalid
    return sku.strip(), quantity


def _emit_order(order: PurchaseOrder, as_json: bool) -> None:
    if as_json:
        emit_json(order.to_json(), sys.stdout)
        return
    emit_table(
        ["NUMBER", "STATE", "PART", "QUANTITY", "UNIT COST", "AMOUNT"],
        [
            [
                order.number,
                order.state.value,
                line.part_id,
                str(line.quantity),
                line.unit_cost.render(),
                line.amount.render(),
            ]
            for line in order.lines
        ],
        sys.stdout,
    )
    click.echo(f"total {order.total.render()}")


register(purchase_group)
