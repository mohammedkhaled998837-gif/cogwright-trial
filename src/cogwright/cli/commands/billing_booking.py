"""`cogwright billing`: booking work onto a job."""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.enums import InvoiceState, RateClass, parse_enum
from cogwright.specs.hours import Hours

RATE_CLASSES = [member.value for member in RateClass]
INVOICE_STATES = [member.value for member in InvoiceState]


def register(group: click.Group) -> None:
    """Attach these billing commands to the billing group."""
    for command in (labour_command, part_command, unbook_command, unfit_command):
        group.add_command(command)


@click.command("labour")
@click.argument("number")
@click.option("--technician", required=True, help="Who did the work.")
@click.option(
    "--class",
    "class_text",
    required=True,
    type=click.Choice(RATE_CLASSES),
    help="Labour class, which decides the rate.",
)
@click.option("--hours", required=True, help="Hours worked, for example 1.25.")
@click.option("--on", "performed_on", required=True, help="The day the work was done (YYYY-MM-DD).")
@click.option("--json", "as_json", is_flag=True, help="Emit the booked line as JSON.")
@click.pass_context
def labour_command(
    ctx: click.Context,
    number: str,
    technician: str,
    class_text: str,
    hours: str,
    performed_on: str,
    as_json: bool,
) -> None:
    """Book hours against a job at the rate card."""
    with runtime_from(ctx) as runtime:
        billing = runtime.billing()
        order = runtime.work_orders().by_number(number)
        line = billing.book_labour(
            order.id,
            actor=runtime.settings.actor,
            technician=technician,
            rate_class=parse_enum(RateClass, class_text, field="class"),
            hours=Hours.parse(hours),
            performed_on=performed_on,
        )
    if as_json:
        emit_json(line.to_json(), sys.stdout)
        return
    emit_table(
        ["JOB", "TECHNICIAN", "CLASS", "HOURS", "RATE", "AMOUNT"],
        [
            [
                number,
                line.technician,
                line.rate_class.value,
                line.hours.render(),
                line.rate.render(),
                line.amount.render(),
            ]
        ],
        sys.stdout,
    )


@click.command("part")
@click.argument("number")
@click.option("--sku", required=True, help="Catalogue sku of the part fitted.")
@click.option("--quantity", required=True, type=int, help="How many were fitted.")
@click.option("--on", "performed_on", help="Original fit day for a correction (YYYY-MM-DD).")
@click.option("--note", default="", help="Where it went or why it was fitted.")
@click.option("--json", "as_json", is_flag=True, help="Emit the booked line as JSON.")
@click.pass_context
def part_command(
    ctx: click.Context,
    number: str,
    sku: str,
    quantity: int,
    performed_on: str | None,
    note: str,
    as_json: bool,
) -> None:
    """Fit a part to a job, taking it off the shelf."""
    with runtime_from(ctx) as runtime:
        billing = runtime.billing()
        order = runtime.work_orders().by_number(number)
        line = billing.fit_part(
            order.id,
            actor=runtime.settings.actor,
            sku=sku,
            performed_on=performed_on,
            quantity=quantity,
            note=note,
        )
    if as_json:
        emit_json(line.to_json(), sys.stdout)
        return
    emit_table(
        ["JOB", "SKU", "QUANTITY", "UNIT PRICE", "AMOUNT"],
        [[number, sku, str(line.quantity), line.unit_price.render(), line.amount.render()]],
        sys.stdout,
    )


@click.command("unbook")
@click.argument("number")
@click.argument("line_id")
@click.option("--reason", required=True, help="Why the hours are coming off the job.")
@click.option("--json", "as_json", is_flag=True, help="Emit the removed line as JSON.")
@click.pass_context
def unbook_command(
    ctx: click.Context, number: str, line_id: str, reason: str, as_json: bool
) -> None:
    """Take wrongly booked hours off a job."""
    with runtime_from(ctx) as runtime:
        order = runtime.work_orders().by_number(number)
        line = runtime.billing().unbook_labour(
            order.id, actor=runtime.settings.actor, line_id=line_id, reason=reason
        )
    if as_json:
        emit_json(line.to_json(), sys.stdout)
        return
    emit_table(
        ["JOB", "TECHNICIAN", "HOURS", "AMOUNT", "REASON"],
        [[number, line.technician, line.hours.render(), line.amount.render(), reason]],
        sys.stdout,
    )


@click.command("unfit")
@click.argument("number")
@click.argument("line_id")
@click.option(
    "--quantity", default=None, type=int, help="How many go back; all of them by default."
)
@click.option("--reason", required=True, help="Why the part is coming off the job.")
@click.option("--json", "as_json", is_flag=True, help="Emit the remaining line as JSON.")
@click.pass_context
def unfit_command(
    ctx: click.Context,
    number: str,
    line_id: str,
    quantity: int | None,
    reason: str,
    as_json: bool,
) -> None:
    """Take a part back off a job and put it on the shelf."""
    with runtime_from(ctx) as runtime:
        order = runtime.work_orders().by_number(number)
        line = runtime.billing().unfit_part(
            order.id,
            actor=runtime.settings.actor,
            line_id=line_id,
            reason=reason,
            quantity=quantity,
        )
    if as_json:
        emit_json({} if line is None else line.to_json(), sys.stdout)
        return
    if line is None:
        click.echo(f"{line_id} taken off {number}; nothing of it is left on the job")
        return
    emit_table(
        ["JOB", "LINE", "QUANTITY LEFT", "AMOUNT"],
        [[number, line.id, str(line.quantity), line.amount.render()]],
        sys.stdout,
    )
