"""The dry-run previews: what a billing command would do, printed and not recorded.

Every preview in the billing commands goes through here so the shape of a preview is decided
once. They are pure printing: the arithmetic they show comes from the domain, never from this
module, which is what keeps a preview from promising something the write would refuse.
"""

from __future__ import annotations

import sys
from typing import Any

import click

from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.records.billing_documents import Invoice


def _emit_invoice_preview(preview: Any, as_json: bool) -> None:
    """What the invoice would say, and whether the account has room for it."""
    if as_json:
        emit_json(preview.to_json(), sys.stdout)
        return
    emit_table(
        ["CUSTOMER", "SUBTOTAL", "TAX", "TOTAL", "DUE", "ROOM AFTER"],
        [
            [
                preview.customer_code,
                preview.subtotal.render(),
                preview.tax.render(),
                preview.total.render(),
                preview.due_on,
                "no limit" if preview.headroom_after is None else preview.headroom_after.render(),
            ]
        ],
        sys.stdout,
    )
    click.echo(f"{preview.total.render()} for {preview.customer_code} (nothing recorded)")


def _emit_receipt_preview(preview: Any, as_json: bool) -> None:
    """Show the split a receipt would make, and say plainly that nothing was written."""
    if as_json:
        emit_json(preview.to_json(), sys.stdout)
        return
    emit_table(
        ["INVOICE", "WOULD PAY", "LEFT AFTER"],
        [
            [
                allocation.invoice_number,
                allocation.amount.render(),
                allocation.outstanding_after.render(),
            ]
            for allocation in preview.allocations
        ],
        sys.stdout,
    )
    click.echo(
        f"{preview.amount.render()} from {preview.customer_code} would leave "
        f"{preview.owed_after.render()} owed (nothing recorded)"
    )


def _emit_payment_preview(preview: Any, as_json: bool) -> None:
    """What the payment would do: the balance before, what it pays, the balance after."""
    if as_json:
        emit_json(
            {
                "number": preview.number,
                "currency": preview.currency,
                "outstanding_before": preview.outstanding_before.render(),
                "paying": preview.paying.render(),
                "recovered": preview.recovered.render(),
                "outstanding_after": preview.outstanding_after.render(),
            },
            sys.stdout,
        )
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["number", preview.number],
            ["outstanding before", f"{preview.currency} {preview.outstanding_before.render()}"],
            ["paying", f"{preview.currency} {preview.paying.render()}"],
            ["of it a recovery", f"{preview.currency} {preview.recovered.render()}"],
            ["outstanding after", f"{preview.currency} {preview.outstanding_after.render()}"],
            ["recorded", "no, this was a dry run"],
        ],
        sys.stdout,
    )


def _emit_refund_preview(preview: Any, as_json: bool) -> None:
    """What the refund would do: what was paid, what goes back, what the balance becomes."""
    if as_json:
        emit_json(
            {
                "number": preview.number,
                "currency": preview.currency,
                "paid_before": preview.paid_before.render(),
                "refunding": preview.refunding.render(),
                "paid_after": preview.paid_after.render(),
                "outstanding_after": preview.outstanding_after.render(),
            },
            sys.stdout,
        )
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["number", preview.number],
            ["paid before", f"{preview.currency} {preview.paid_before.render()}"],
            ["refunding", f"{preview.currency} {preview.refunding.render()}"],
            ["paid after", f"{preview.currency} {preview.paid_after.render()}"],
            ["outstanding after", f"{preview.currency} {preview.outstanding_after.render()}"],
            ["recorded", "no, this was a dry run"],
        ],
        sys.stdout,
    )


def _emit_credit_preview(preview: Any, as_json: bool) -> None:
    """What the credit note would do: the balance before, the tax share, the balance after."""
    if as_json:
        emit_json(
            {
                "number": preview.number,
                "currency": preview.currency,
                "outstanding_before": preview.outstanding_before.render(),
                "credited_before": preview.credited_before.render(),
                "crediting": preview.crediting.render(),
                "tax_share": preview.tax_share.render(),
                "outstanding_after": preview.outstanding_after.render(),
            },
            sys.stdout,
        )
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["number", preview.number],
            ["outstanding before", f"{preview.currency} {preview.outstanding_before.render()}"],
            ["credited before", f"{preview.currency} {preview.credited_before.render()}"],
            ["crediting", f"{preview.currency} {preview.crediting.render()}"],
            ["tax share", f"{preview.currency} {preview.tax_share.render()}"],
            ["outstanding after", f"{preview.currency} {preview.outstanding_after.render()}"],
            ["recorded", "no, this was a dry run"],
        ],
        sys.stdout,
    )


def _emit_preview(preview: Any, as_json: bool) -> None:
    """What the write-off would do: the balance before, what is given up, the balance after."""
    if as_json:
        emit_json(
            {
                "number": preview.number,
                "currency": preview.currency,
                "outstanding_before": preview.outstanding_before.render(),
                "written_off_before": preview.written_off_before.render(),
                "giving_up": preview.giving_up.render(),
                "outstanding_after": preview.outstanding_after.render(),
            },
            sys.stdout,
        )
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["number", preview.number],
            ["outstanding before", f"{preview.currency} {preview.outstanding_before.render()}"],
            ["written off before", f"{preview.currency} {preview.written_off_before.render()}"],
            ["giving up", f"{preview.currency} {preview.giving_up.render()}"],
            ["outstanding after", f"{preview.currency} {preview.outstanding_after.render()}"],
            ["recorded", "no, this was a dry run"],
        ],
        sys.stdout,
    )


def _emit_invoice(invoice: Invoice, as_json: bool) -> None:
    if as_json:
        emit_json(invoice.to_json(), sys.stdout)
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["number", invoice.number],
            *([["supplement to", invoice.supplement_to]] if invoice.supplement_to else []),
            ["state", invoice.state.value],
            ["subtotal", f"{invoice.currency} {invoice.subtotal.render()}"],
            ["tax", f"{invoice.currency} {invoice.tax.render()}"],
            ["total", f"{invoice.currency} {invoice.total.render()}"],
            ["paid", f"{invoice.currency} {invoice.paid.render()}"],
            ["credited", f"{invoice.currency} {invoice.credited_amount.render()}"],
            ["written off", f"{invoice.currency} {invoice.written_off_amount.render()}"],
            ["outstanding", f"{invoice.currency} {invoice.outstanding.render()}"],
            ["issued", invoice.issued_at or ""],
            ["due", invoice.due_at or ""],
        ],
        sys.stdout,
    )
