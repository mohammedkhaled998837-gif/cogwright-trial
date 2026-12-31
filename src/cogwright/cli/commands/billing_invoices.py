"""The invoice commands: issue, pay in part, void, and list."""

from __future__ import annotations

import sys

import click

from cogwright.cli.commands.billing_adjustments import register as register_adjustments
from cogwright.cli.commands.billing_previews import (
    _emit_invoice,
    _emit_invoice_preview,
    _emit_payment_preview,
    _emit_receipt_preview,
)
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.calendar import report_cutoff_before
from cogwright.specs.clock import day_of, from_iso
from cogwright.specs.enums import InvoiceState, RateClass, parse_enum
from cogwright.specs.errors import NoResultError
from cogwright.specs.hours import Hours
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import Invoice

#: The invoice states a listing may be filtered by.
INVOICE_STATES = [member.value for member in InvoiceState]


def register(group: click.Group) -> None:
    """Attach the invoice commands to the billing group."""
    for command in (
        close_month_command,
        invoice_command,
        supplement_command,
        pay_command,
        receipt_command,
        terms_command,
        invoices_command,
    ):
        group.add_command(command)
    register_adjustments(group)


@click.command("close-month")
@click.argument("month")
@click.option("--json", "as_json", is_flag=True, help="Emit the closed month as JSON.")
@click.pass_context
def close_month_command(ctx: click.Context, month: str, as_json: bool) -> None:
    """Close YYYY-MM to new postings. Later corrections keep their own dates."""
    with runtime_from(ctx) as runtime:
        runtime.billing().close_month(month, actor=runtime.settings.actor)
    if as_json:
        emit_json({"closed": month}, sys.stdout)
    else:
        click.echo(f"Closed {month}")


@click.command("terms")
@click.argument("invoice_number")
@click.option("--days", required=True, type=int, help="How many days from issue the bill is due.")
@click.option("--json", "as_json", is_flag=True, help="Emit the invoice as JSON.")
@click.pass_context
def terms_command(ctx: click.Context, invoice_number: str, days: int, as_json: bool) -> None:
    """Re-make a bill's terms while it is still open."""
    with runtime_from(ctx) as runtime:
        invoice = runtime.billing().move_due_date(
            invoice_number, actor=runtime.settings.actor, days=days
        )
    _emit_invoice(invoice, as_json)


@click.command("invoice")
@click.argument("number")
@click.option("--note", default="", help="Note shown on the invoice.")
@click.option(
    "--dry-run",
    "dry_run",
    is_flag=True,
    help="Show what the invoice would say, and record nothing.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the invoice as JSON.")
@click.pass_context
def invoice_command(
    ctx: click.Context, number: str, note: str, dry_run: bool, as_json: bool
) -> None:
    """Bill the accepted quotation for a released job."""
    with runtime_from(ctx) as runtime:
        billing = runtime.billing()
        order = runtime.work_orders().by_number(number)
        if dry_run:
            preview = billing.invoice_preview(order.id)
            _emit_invoice_preview(preview, as_json)
            return
        invoice = billing.invoice(order.id, actor=runtime.settings.actor, note=note)
    _emit_invoice(invoice, as_json)


@click.command("supplement")
@click.argument("invoice_number")
@click.option("--amount", help="Additional charge including tax.")
@click.option("--total", help="Corrected job total including tax, after all credits.")
@click.option("--hours", help="Extra hours at the rate on the work day.")
@click.option("--class", "class_text", type=click.Choice([c.value for c in RateClass]))
@click.option("--on", "performed_on", help="Original work day for extra hours (YYYY-MM-DD).")
@click.option("--reason", required=True, help="Why the additional charge is due.")
@click.option("--json", "as_json", is_flag=True, help="Emit the supplementary invoice as JSON.")
@click.pass_context
def supplement_command(
    ctx: click.Context,
    invoice_number: str,
    amount: str | None,
    total: str | None,
    hours: str | None,
    class_text: str | None,
    performed_on: str | None,
    reason: str,
    as_json: bool,
) -> None:
    """Issue a supplementary bill for an extra charge on a paid or part-paid job."""
    with runtime_from(ctx) as runtime:
        billing = runtime.billing()
        currency = billing.invoice_by_number(invoice_number).currency
        invoice = billing.supplement(
            invoice_number,
            actor=runtime.settings.actor,
            reason=reason,
            amount=Money.parse(amount, currency) if amount is not None else None,
            total=Money.parse(total, currency) if total is not None else None,
            hours=Hours.parse(hours) if hours is not None else None,
            rate_class=RateClass(class_text) if class_text else None,
            performed_on=performed_on,
        )
    _emit_invoice(invoice, as_json)


@click.command("pay")
@click.argument("invoice_number")
@click.option("--on", default=None, help="Actual payment day (YYYY-MM-DD), default today.")
@click.option("--reference", default=None, help="Unique reference on the receipt.")
@click.option("--amount", required=True, help="How much was paid.")
@click.option(
    "--dry-run",
    "dry_run",
    is_flag=True,
    help="Show what the payment would leave, and record nothing.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the invoice as JSON.")
@click.pass_context
def pay_command(
    ctx: click.Context,
    invoice_number: str,
    amount: str,
    on: str | None,
    reference: str | None,
    dry_run: bool,
    as_json: bool,
) -> None:
    """Record a payment against an invoice."""
    with runtime_from(ctx) as runtime:
        if dry_run:
            preview = runtime.billing().preview_payment(
                invoice_number,
                on=on,
                reference=reference,
                amount=Money.parse(amount, runtime.settings.currency),
            )
            _emit_payment_preview(preview, as_json)
            return
        invoice = runtime.billing().pay(
            invoice_number,
            on=on,
            reference=reference,
            actor=runtime.settings.actor,
            amount=Money.parse(amount, runtime.settings.currency),
        )
    _emit_invoice(invoice, as_json)


@click.command("receipt")
@click.argument("customer_reference")
@click.option("--on", default=None, help="Actual payment day (YYYY-MM-DD), default today.")
@click.option("--reference", default=None, help="Unique reference on the receipt.")
@click.option("--amount", required=True, help="How much the customer paid.")
@click.option(
    "--dry-run",
    "dry_run",
    is_flag=True,
    help="Show which invoices the receipt would settle, and record nothing.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the receipt as JSON.")
@click.pass_context
def receipt_command(
    ctx: click.Context,
    customer_reference: str,
    amount: str,
    on: str | None,
    reference: str | None,
    dry_run: bool,
    as_json: bool,
) -> None:
    """Book one payment against the oldest invoices the account owes."""
    with runtime_from(ctx) as runtime:
        customers = runtime.customers()
        customer = (
            customers.get(customer_reference)
            if customer_reference.startswith("cus_")
            else customers.by_code(customer_reference)
        )
        receipts = runtime.receipts()
        money = Money.parse(amount, runtime.settings.currency)
        if dry_run:
            preview = receipts.preview(customer.id, amount=money, on=on, reference=reference)
            _emit_receipt_preview(preview, as_json)
            return
        receipt = receipts.receipt(
            customer.id,
            actor=runtime.settings.actor,
            amount=money,
            on=on,
            reference=reference,
        )
    if as_json:
        emit_json(receipt.to_json(), sys.stdout)
        return
    emit_table(
        ["INVOICE", "PAID", "LEFT"],
        [
            [
                allocation.invoice_number,
                allocation.amount.render(),
                allocation.outstanding_after.render(),
            ]
            for allocation in receipt.allocations
        ],
        sys.stdout,
    )
    click.echo(f"{receipt.amount.render()} from {receipt.customer_code}")


def _sorted(invoices: list[Invoice], sort: str) -> list[Invoice]:
    """The list ordered by the column asked for, newest or biggest first.

    The default order is what the repository returns - newest issue date first - so a caller
    that asks for nothing keeps the order the rest of the tool uses. Every key sorts
    descending because the question is always "the biggest" or "the latest", and the invoice
    number breaks ties so two bills of the same size always print in the same order.
    """
    if sort == "due":
        return sorted(
            invoices, key=lambda invoice: (invoice.due_at or "", invoice.number), reverse=True
        )
    if sort == "total":
        return sorted(
            invoices, key=lambda invoice: (invoice.total.minor, invoice.number), reverse=True
        )
    if sort == "outstanding":
        return sorted(
            invoices,
            key=lambda invoice: (invoice.outstanding.minor, invoice.number),
            reverse=True,
        )
    return sorted(
        invoices, key=lambda invoice: (invoice.issued_at or "", invoice.number), reverse=True
    )


@click.command("invoices")
@click.option(
    "--state",
    "state_text",
    default=None,
    type=click.Choice(INVOICE_STATES),
    help="Only invoices in this state.",
)
@click.option("--limit", default=100, show_default=True, help="Maximum rows to return.")
@click.option("--since", "since", default=None, help="Only bills issued from this date on.")
@click.option("--until", "until", default=None, help="Only bills issued before this date.")
@click.option("--customer", "customer_code", default=None, help="Only this account's bills.")
@click.option(
    "--unpaid",
    "unpaid",
    is_flag=True,
    help="Only bills that still have money owed on them.",
)
@click.option(
    "--overdue",
    "overdue",
    is_flag=True,
    help="Only bills past their due date with money still owed.",
)
@click.option(
    "--sort",
    "sort",
    default="issued",
    show_default=True,
    type=click.Choice(("issued", "due", "total", "outstanding")),
    help="Order the list by this column, biggest or latest first.",
)
@click.option(
    "--min-amount",
    "min_amount",
    default=None,
    help="Only bills whose total is at least this much.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the listing as JSON.")
@click.pass_context
def invoices_command(
    ctx: click.Context,
    state_text: str | None,
    limit: int,
    since: str | None,
    until: str | None,
    customer_code: str | None,
    unpaid: bool,
    overdue: bool,
    sort: str,
    min_amount: str | None,
    as_json: bool,
) -> None:
    """List invoices, newest first, optionally inside a window of issue dates."""
    with runtime_from(ctx) as runtime:
        invoices = runtime.billing().invoices(
            state=None
            if state_text is None
            else parse_enum(InvoiceState, state_text, field="state"),
            limit=limit,
            since=since,
            until=until,
            customer_code=customer_code,
        )
        if unpaid:
            invoices = [invoice for invoice in invoices if not invoice.outstanding.is_zero]
        if overdue:
            cutoff = report_cutoff_before(until, runtime.clock.zone)
            today = day_of(cutoff, runtime.clock.zone) if cutoff else runtime.clock.today()
            invoices = [
                invoice
                for invoice in invoices
                if not invoice.outstanding.is_zero
                and invoice.due_at is not None
                and day_of(from_iso(invoice.due_at), runtime.clock.zone) < today
            ]
        if min_amount is not None:
            floor = Money.parse(min_amount, runtime.settings.currency).minor
            invoices = [invoice for invoice in invoices if invoice.total.minor >= floor]
        invoices = _sorted(invoices, sort)
    if as_json:
        emit_json([invoice.to_json() for invoice in invoices], sys.stdout)
    elif invoices:
        emit_table(
            ["NUMBER", "STATE", "TOTAL", "PAID", "OUTSTANDING", "DUE"],
            [
                [
                    i.number,
                    i.state.value,
                    i.total.render(),
                    i.paid.render(),
                    i.outstanding.render(),
                    i.due_at or "",
                ]
                for i in invoices
            ],
            sys.stdout,
        )
    if not invoices:
        raise NoResultError("no invoices match", state=state_text)
