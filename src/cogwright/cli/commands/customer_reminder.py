"""`cogwright customer reminder`: the bills one account has let go past their due date.

The letter is written from what is overdue and nothing else, so a bill that is not due yet never
appears in it. Each line carries the bill, the day it was due and what is still owed, and the
total closes the letter because that is the figure the account is being asked for.
"""

from __future__ import annotations

import sys
from typing import Any

import click

from cogwright.cli.commands.customer import customer_group
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.errors import NoResultError


@customer_group.command("reminder")
@click.argument("reference")
@click.option("--json", "as_json", is_flag=True, help="Emit the reminder as JSON.")
@click.option(
    "--letter",
    "letter",
    is_flag=True,
    help="Print the reminder as a letter to send, instead of a table.",
)
@click.pass_context
def reminder_command(ctx: click.Context, reference: str, as_json: bool, letter: bool) -> None:
    """The bills one account has let go past its due date."""
    with runtime_from(ctx) as runtime:
        bills = runtime.reports().reminder(reference)
    if not bills:
        raise NoResultError(f"{reference} has nothing past its due date")
    if as_json:
        emit_json(
            [
                {
                    "number": bill.number,
                    "due_at": bill.due_at,
                    "outstanding": bill.outstanding.render(),
                }
                for bill in bills
            ],
            sys.stdout,
        )
        return
    if letter:
        click.echo(letter_for(reference, bills))
        return
    emit_table(
        ["BILL", "DUE", "OUTSTANDING"],
        [[bill.number, bill.due_at[:10], bill.outstanding.render()] for bill in bills],
        sys.stdout,
    )
    total = sum(bill.outstanding.minor for bill in bills)
    click.echo(f"{reference} owes {bills[0].outstanding.currency} {total / 100:.2f}")


def letter_for(reference: str, bills: list[Any]) -> str:
    """The reminder as a letter an operator can send, with the total to pay at the end.

    The letter names one bill per line and closes on the figure, because that is the only number
    the account is being asked for. It says what is late and never what is not: a bill inside its
    terms in a reminder reads as an accusation.
    """
    lines = [
        f"Dear {reference},",
        "",
        "Our records show these bills past their due date:",
        "",
    ]
    lines.extend(
        f"  {bill.number}   due {bill.due_at[:10]}   {bill.outstanding.render()}" for bill in bills
    )
    total = sum(bill.outstanding.minor for bill in bills)
    currency = bills[0].outstanding.currency
    lines.extend(
        [
            "",
            f"Total outstanding: {currency} {total / 100:.2f}",
            "",
            "If any of these has been paid, send us the reference and we will correct the record.",
            "",
        ]
    )
    return "\n".join(lines)
