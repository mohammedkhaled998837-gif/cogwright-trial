"""`cogwright billing`: pricing the work and the customer's answer."""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.enums import InvoiceState, RateClass
from cogwright.specs.errors import NoResultError
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import Quotation

RATE_CLASSES = [member.value for member in RateClass]
INVOICE_STATES = [member.value for member in InvoiceState]


def register(group: click.Group) -> None:
    """Attach these billing commands to the billing group."""
    for command in (
        lines_command,
        quote_command,
        accept_command,
        decline_command,
        quotations_command,
    ):
        group.add_command(command)


@click.command("lines")
@click.argument("number")
@click.option("--json", "as_json", is_flag=True, help="Emit both sets of lines as JSON.")
@click.pass_context
def lines_command(ctx: click.Context, number: str, as_json: bool) -> None:
    """Show the labour and parts booked to a job."""
    with runtime_from(ctx) as runtime:
        billing = runtime.billing()
        order = runtime.work_orders().by_number(number)
        labour = billing.labour_lines(order.id)
        parts = billing.part_lines(order.id)
        skus = {row.part_id: runtime.catalogue().part(row.part_id).sku for row in parts}
    if as_json:
        emit_json(
            {
                "labour": [line.to_json() for line in labour],
                "parts": [line.to_json() for line in parts],
            },
            sys.stdout,
        )
        return
    if labour:
        emit_table(
            ["LINE ID", "TECHNICIAN", "CLASS", "HOURS", "RATE", "AMOUNT", "DAY"],
            [
                [
                    line.id,
                    line.technician,
                    line.rate_class.value,
                    line.hours.render(),
                    line.rate.render(),
                    line.amount.render(),
                    line.performed_on,
                ]
                for line in labour
            ],
            sys.stdout,
        )
    if parts:
        emit_table(
            ["LINE ID", "SKU", "QUANTITY", "UNIT PRICE", "AMOUNT", "NOTE"],
            [
                [
                    line.id,
                    skus[line.part_id],
                    str(line.quantity),
                    line.unit_price.render(),
                    line.amount.render(),
                    line.note,
                ]
                for line in parts
            ],
            sys.stdout,
        )
    if not labour and not parts:
        raise NoResultError("nothing is booked to that job yet", number=number)


@click.command("quote")
@click.argument("number")
@click.option("--discount", default=None, help="Discount off the subtotal.")
@click.option("--note", default="", help="Note shown on the quotation.")
@click.option("--json", "as_json", is_flag=True, help="Emit the quotation as JSON.")
@click.pass_context
def quote_command(
    ctx: click.Context,
    number: str,
    discount: str | None,
    note: str,
    as_json: bool,
) -> None:
    """Price the booked work and issue it as a new revision."""
    with runtime_from(ctx) as runtime:
        billing = runtime.billing()
        order = runtime.work_orders().by_number(number)
        quotation = billing.issue_quotation(
            order.id,
            actor=runtime.settings.actor,
            discount=None if discount is None else Money.parse(discount, runtime.settings.currency),
            note=note,
        )
    _emit_quotation(quotation, as_json)


@click.command("accept")
@click.argument("number")
@click.option("--json", "as_json", is_flag=True, help="Emit the quotation as JSON.")
@click.pass_context
def accept_command(ctx: click.Context, number: str, as_json: bool) -> None:
    """Accept the open quotation and approve the work."""
    with runtime_from(ctx) as runtime:
        billing = runtime.billing()
        order = runtime.work_orders().by_number(number)
        quotation = billing.accept_quotation(order.id, actor=runtime.settings.actor)
    _emit_quotation(quotation, as_json)


@click.command("decline")
@click.argument("number")
@click.option("--json", "as_json", is_flag=True, help="Emit the quotation as JSON.")
@click.pass_context
def decline_command(ctx: click.Context, number: str, as_json: bool) -> None:
    """Decline the open quotation and cancel the job."""
    with runtime_from(ctx) as runtime:
        billing = runtime.billing()
        order = runtime.work_orders().by_number(number)
        quotation = billing.decline_quotation(order.id, actor=runtime.settings.actor)
    _emit_quotation(quotation, as_json)


@click.command("quotations")
@click.argument("number")
@click.option("--json", "as_json", is_flag=True, help="Emit the revisions as JSON.")
@click.pass_context
def quotations_command(ctx: click.Context, number: str, as_json: bool) -> None:
    """Show every revision of a job's quotation."""
    with runtime_from(ctx) as runtime:
        billing = runtime.billing()
        order = runtime.work_orders().by_number(number)
        revisions = billing.quotations(order.id)
    if as_json:
        emit_json([quotation.to_json() for quotation in revisions], sys.stdout)
    elif revisions:
        emit_table(
            ["REVISION", "STATE", "SUBTOTAL", "DISCOUNT", "COVERED", "TAX", "TOTAL"],
            [
                [
                    str(q.revision),
                    q.state.value,
                    q.subtotal.render(),
                    q.discount.render(),
                    q.covered.render(),
                    q.tax.render(),
                    q.total.render(),
                ]
                for q in revisions
            ],
            sys.stdout,
        )
    if not revisions:
        raise NoResultError("that job has no quotations yet", number=number)


def _emit_quotation(quotation: Quotation, as_json: bool) -> None:
    if as_json:
        emit_json(quotation.to_json(), sys.stdout)
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["id", quotation.id],
            ["revision", str(quotation.revision)],
            ["state", quotation.state.value],
            ["labour", f"{quotation.currency} {quotation.labour.render()}"],
            ["parts", f"{quotation.currency} {quotation.parts.render()}"],
            ["subtotal", f"{quotation.currency} {quotation.subtotal.render()}"],
            ["discount", f"{quotation.currency} {quotation.discount.render()}"],
            ["covered", f"{quotation.currency} {quotation.covered.render()}"],
            ["tax", f"{quotation.currency} {quotation.tax.render()}"],
            ["total", f"{quotation.currency} {quotation.total.render()}"],
            ["issued", quotation.issued_at or ""],
            ["expires", quotation.expires_at or ""],
        ],
        sys.stdout,
    )
