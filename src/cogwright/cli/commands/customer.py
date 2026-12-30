"""`cogwright customer`: create, list, show, update and delete customer accounts."""

from __future__ import annotations

import sys
from typing import Any

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.enums import PaymentTerms, parse_enum
from cogwright.specs.errors import NoResultError, UsageError
from cogwright.specs.money import Money
from cogwright.specs.records import Customer

TERMS = [member.value for member in PaymentTerms]


@click.group("customer")
def customer_group() -> None:
    """Manage customer accounts."""


@customer_group.command("create")
@click.option("--code", required=True, help="Short account code, for example ACME.")
@click.option("--name", required=True, help="Legal or trading name.")
@click.option("--currency", default="USD", show_default=True, help="ISO 4217 billing currency.")
@click.option(
    "--terms",
    "terms_text",
    default="net_30",
    show_default=True,
    type=click.Choice(TERMS),
    help="Payment terms.",
)
@click.option("--tax-exempt", is_flag=True, help="The account is exempt from tax.")
@click.option("--notes", default="", help="Free-form note kept with the account.")
@click.option("--json", "as_json", is_flag=True, help="Emit the created record as JSON.")
@click.pass_context
def create_command(
    ctx: click.Context,
    code: str,
    name: str,
    currency: str,
    terms_text: str,
    tax_exempt: bool,
    notes: str,
    as_json: bool,
) -> None:
    """Create a customer account."""
    with runtime_from(ctx) as runtime:
        customer = runtime.customers().create(
            actor=runtime.settings.actor,
            code=code,
            name=name,
            currency=currency,
            terms=parse_enum(PaymentTerms, terms_text, field="terms"),
            tax_exempt=tax_exempt,
            notes=notes,
        )
    _emit_customer(customer, as_json)


@customer_group.command("list")
@click.option("--limit", default=100, show_default=True, help="Maximum rows to return.")
@click.option("--offset", default=0, show_default=True, help="Rows to skip.")
@click.option(
    "--with-balance",
    "with_balance",
    is_flag=True,
    help="Show what each account owes, biggest debt first.",
)
@click.option(
    "--min-owed",
    "min_owed",
    default=None,
    help="Only accounts owing at least this much, in the shop's currency.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the listing as JSON.")
@click.pass_context
def list_command(
    ctx: click.Context,
    limit: int,
    offset: int,
    with_balance: bool,
    min_owed: str | None,
    as_json: bool,
) -> None:
    """List customer accounts, ordered by code."""
    with runtime_from(ctx) as runtime:
        customers = runtime.customers().list(limit=limit, offset=offset)
        if with_balance or min_owed is not None:
            _emit_with_balance(runtime, customers, min_owed, as_json)
            return
    if as_json:
        emit_json([customer.to_json() for customer in customers], sys.stdout)
    elif customers:
        emit_table(
            ["CODE", "NAME", "CURRENCY", "TERMS", "TAX EXEMPT"],
            [
                [c.code, c.name, c.currency, c.terms.value, "yes" if c.tax_exempt else "no"]
                for c in customers
            ],
            sys.stdout,
        )
    if not customers:
        raise NoResultError("no customer accounts exist yet")


def _emit_with_balance(
    runtime: Any, customers: list[Any], min_owed: str | None, as_json: bool
) -> None:
    """The accounts beside what each owes, biggest debt first.

    The balance is the one the ageing report computes, so two screens that name the same
    account cannot show two different debts. An account owing nothing is printed with a zero
    rather than left out: a list of who owes what is read for the zeroes too.
    """
    owed = {row.customer_code: row.total for row in runtime.reports().aging_by_customer()}
    floor = 0 if min_owed is None else Money.parse(min_owed, runtime.settings.currency).minor
    rows = [
        (customer, owed.get(customer.code, Money(0, customer.currency))) for customer in customers
    ]
    if min_owed is not None:
        rows = [(customer, due) for customer, due in rows if due.minor >= floor]
    rows.sort(key=lambda pair: (-pair[1].minor, pair[0].code))
    if as_json:
        emit_json(
            [{**customer.to_json(), "owes": due.to_json()} for customer, due in rows],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CODE", "NAME", "CURRENCY", "OWES"],
            [
                [customer.code, customer.name, customer.currency, due.render()]
                for customer, due in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no account owes that much")


@customer_group.command("show")
@click.argument("reference")
@click.option("--json", "as_json", is_flag=True, help="Emit the record as JSON.")
@click.pass_context
def show_command(ctx: click.Context, reference: str, as_json: bool) -> None:
    """Show one account by code or id."""
    with runtime_from(ctx) as runtime:
        service = runtime.customers()
        customer = (
            service.by_code(reference)
            if not reference.startswith("cus_")
            else service.get(reference)
        )
    _emit_customer(customer, as_json)


@customer_group.command("update")
@click.argument("customer_id")
@click.option("--name", default=None, help="New name.")
@click.option("--terms", "terms_text", default=None, type=click.Choice(TERMS), help="New terms.")
@click.option("--tax-exempt/--taxable", "tax_exempt", default=None, help="Change tax status.")
@click.option("--notes", default=None, help="Replace the note.")
@click.option("--json", "as_json", is_flag=True, help="Emit the updated record as JSON.")
@click.pass_context
def update_command(
    ctx: click.Context,
    customer_id: str,
    name: str | None,
    terms_text: str | None,
    tax_exempt: bool | None,
    notes: str | None,
    as_json: bool,
) -> None:
    """Change the mutable fields of an account."""
    with runtime_from(ctx) as runtime:
        customer = runtime.customers().update(
            customer_id,
            actor=runtime.settings.actor,
            name=name,
            terms=None
            if terms_text is None
            else parse_enum(PaymentTerms, terms_text, field="terms"),
            tax_exempt=tax_exempt,
            notes=notes,
        )
    _emit_customer(customer, as_json)


@customer_group.command("credit-limit")
@click.argument("reference")
@click.option("--amount", default=None, help="Cap what the account may owe at once.")
@click.option("--none", "clear", is_flag=True, help="Remove the cap.")
@click.option("--json", "as_json", is_flag=True, help="Emit the updated record as JSON.")
@click.pass_context
def credit_limit_command(
    ctx: click.Context,
    reference: str,
    amount: str | None,
    clear: bool,
    as_json: bool,
) -> None:
    """Set or remove the credit limit on an account."""
    if clear and amount is not None:
        raise UsageError("--amount and --none cannot be used together")
    if not clear and amount is None:
        raise UsageError("give --amount, or --none to remove the limit")
    with runtime_from(ctx) as runtime:
        service = runtime.customers()
        customer = (
            service.by_code(reference)
            if not reference.startswith("cus_")
            else service.get(reference)
        )
        updated = service.set_credit_limit(
            customer.id,
            actor=runtime.settings.actor,
            limit=None if clear else Money.parse(amount or "0", runtime.settings.currency),
        )
    _emit_customer(updated, as_json)


@customer_group.command("delete")
@click.argument("customer_id")
@click.option("--yes", is_flag=True, help="Skip the confirmation prompt.")
@click.pass_context
def delete_command(ctx: click.Context, customer_id: str, yes: bool) -> None:
    """Delete an account that has no sites."""
    if not yes:
        click.confirm(f"Delete customer {customer_id}?", abort=True)
    with runtime_from(ctx) as runtime:
        runtime.customers().delete(customer_id, actor=runtime.settings.actor)
    click.echo(f"deleted {customer_id}")


def _emit_customer(customer: Customer, as_json: bool) -> None:
    if as_json:
        emit_json(customer.to_json(), sys.stdout)
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["id", customer.id],
            ["code", customer.code],
            ["name", customer.name],
            ["currency", customer.currency],
            ["terms", customer.terms.value],
            ["tax exempt", "yes" if customer.tax_exempt else "no"],
            [
                "credit limit",
                "none" if customer.credit_limit is None else customer.credit_limit.render(),
            ],
            ["notes", customer.notes],
            ["created", customer.created_at],
            ["updated", customer.updated_at],
        ],
        sys.stdout,
    )


# Imported last: the statement module hangs its command off the group defined above, so the
# import has to come after the group exists.
from cogwright.cli.commands import customer_reminder, customer_statement  # noqa: E402,F401
