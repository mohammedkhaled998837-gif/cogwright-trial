"""`cogwright billing`: book work, quote it, invoice it, take the money."""

from __future__ import annotations

import click

from cogwright.cli.commands import (
    billing_booking,
    billing_invoices,
    billing_quotes,
)
from cogwright.specs.enums import InvoiceState, RateClass

RATE_CLASSES = [member.value for member in RateClass]
INVOICE_STATES = [member.value for member in InvoiceState]


@click.group("billing")
def billing_group() -> None:
    """Book labour and parts, then quote and invoice the work."""


billing_invoices.register(billing_group)
billing_booking.register(billing_group)
billing_quotes.register(billing_group)
