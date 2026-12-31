"""The billing adjustments: void, credit, refund and write-off.

Four commands that change a bill after it exists, kept together because they share one rule: a
credit, a refund and a write-off are documents with a reason on them, and a void is the only one
that removes the charge altogether.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.commands.billing_previews import (
    _emit_credit_preview,
    _emit_invoice,
    _emit_preview,
    _emit_refund_preview,
)
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json
from cogwright.specs.money import Money


def register(group: click.Group) -> None:
    """Attach the adjustment commands to the billing group."""
    for command in (void_command, credit_command, refund_command, write_off_command):
        group.add_command(command)


@click.command("void")
@click.argument("invoice_number")
@click.option(
    "--dry-run",
    "dry_run",
    is_flag=True,
    help="Show what the void would clear, and record nothing.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the invoice as JSON.")
@click.pass_context
def void_command(ctx: click.Context, invoice_number: str, dry_run: bool, as_json: bool) -> None:
    """Void an unpaid invoice."""
    with runtime_from(ctx) as runtime:
        billing = runtime.billing()
        if dry_run:
            preview = billing.void_preview(invoice_number)
            if as_json:
                emit_json(preview.to_json(), sys.stdout)
            else:
                result = (
                    f"the original {preview.supplement_to} stays in place"
                    if preview.supplement_to
                    else "the job goes back to released"
                )
                click.echo(
                    f"{preview.number} would be voided, clearing "
                    f"{preview.outstanding.render()}, and {result} (nothing recorded)"
                )
            return
        invoice = billing.void(invoice_number, actor=runtime.settings.actor)
    _emit_invoice(invoice, as_json)


@click.command("credit")
@click.argument("invoice_number")
@click.option("--amount", required=True, help="How much of the invoice to credit.")
@click.option("--reason", required=True, help="Why the invoice is being credited.")
@click.option(
    "--dry-run",
    "dry_run",
    is_flag=True,
    help="Show the balance the credit would leave, and record nothing.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the invoice as JSON.")
@click.pass_context
def credit_command(
    ctx: click.Context,
    invoice_number: str,
    amount: str,
    reason: str,
    dry_run: bool,
    as_json: bool,
) -> None:
    """Credit part or all of an invoice, with the reason written down."""
    with runtime_from(ctx) as runtime:
        if dry_run:
            preview = runtime.billing().preview_credit(
                invoice_number,
                amount=Money.parse(amount, runtime.settings.currency),
            )
            _emit_credit_preview(preview, as_json)
            return
        invoice = runtime.billing().credit(
            invoice_number,
            actor=runtime.settings.actor,
            amount=Money.parse(amount, runtime.settings.currency),
            reason=reason,
        )
    _emit_invoice(invoice, as_json)


@click.command("refund")
@click.argument("invoice_number")
@click.option("--amount", required=True, help="How much to pay back.")
@click.option("--reason", required=True, help="Why the money is going back.")
@click.option(
    "--dry-run",
    "dry_run",
    is_flag=True,
    help="Show what the refund would leave, and pay nothing.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the invoice as JSON.")
@click.pass_context
def refund_command(
    ctx: click.Context,
    invoice_number: str,
    amount: str,
    reason: str,
    dry_run: bool,
    as_json: bool,
) -> None:
    """Pay money back against an invoice the customer already settled."""
    with runtime_from(ctx) as runtime:
        if dry_run:
            preview = runtime.billing().preview_refund(
                invoice_number,
                amount=Money.parse(amount, runtime.settings.currency),
            )
            _emit_refund_preview(preview, as_json)
            return
        invoice = runtime.billing().refund(
            invoice_number,
            actor=runtime.settings.actor,
            amount=Money.parse(amount, runtime.settings.currency),
            reason=reason,
        )
    _emit_invoice(invoice, as_json)


@click.command("write-off")
@click.argument("invoice_number")
@click.option(
    "--amount",
    default=None,
    help="How much to give up on; leave it out to write off the whole balance.",
)
@click.option("--reason", required=True, help="Why the money is not coming back.")
@click.option(
    "--dry-run",
    "dry_run",
    is_flag=True,
    help="Show the balance the write-off would leave, and record nothing.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the invoice as JSON.")
@click.pass_context
def write_off_command(
    ctx: click.Context,
    invoice_number: str,
    amount: str | None,
    reason: str,
    dry_run: bool,
    as_json: bool,
) -> None:
    """Give up on money the shop has stopped expecting, whole or in part."""
    with runtime_from(ctx) as runtime:
        if dry_run:
            preview = runtime.billing().preview_write_off(
                invoice_number,
                amount=(None if amount is None else Money.parse(amount, runtime.settings.currency)),
            )
            _emit_preview(preview, as_json)
            return
        invoice = runtime.billing().write_off(
            invoice_number,
            actor=runtime.settings.actor,
            reason=reason,
            amount=(None if amount is None else Money.parse(amount, runtime.settings.currency)),
        )
    _emit_invoice(invoice, as_json)
