"""The collections commands: the receivables board and the notices that go out.

The board answers "who owes us and how late is it", which the ageing report cannot:
that one totals a bucket, this one names the invoice and the next move.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.collections import CustomerBoardRow, Receivable
from cogwright.specs.calendar import as_of_moment
from cogwright.specs.errors import NoResultError
from cogwright.specs.money import Money

#: The collections command group.
collections_group = click.Group(
    "collections",
    help="Who owes money, how late it is, and which notice goes out next.",
)


def register(group: click.Group) -> None:
    """Attach the collections commands to the group."""
    for command in (board_command, chase_command, history_command):
        group.add_command(command)


@click.command("board")
@click.option(
    "--as-of",
    "as_of_text",
    default=None,
    help="Age the invoices against this date (YYYY-MM-DD) instead of today.",
)
@click.option(
    "--due-only",
    "due_only",
    is_flag=True,
    help="Only the bills whose next notice has not been sent yet.",
)
@click.option(
    "--min-amount",
    "min_amount",
    default=None,
    help="Only bills owing at least this much.",
)
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of one line per invoice.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the board as JSON.")
@click.pass_context
def board_command(
    ctx: click.Context,
    as_of_text: str | None,
    due_only: bool,
    min_amount: str | None,
    by_customer: bool,
    as_json: bool,
) -> None:
    """List open invoices oldest first, with the notice each one has earned."""
    as_of = as_of_moment(as_of_text)
    with runtime_from(ctx) as runtime:
        service = runtime.collections()
        if by_customer:
            accounts = service.board_by_customer(as_of=as_of)
            if due_only:
                accounts = [row for row in accounts if row.due_notices > 0]
            if min_amount is not None:
                floor = Money.parse(min_amount, runtime.settings.currency).minor
                accounts = [row for row in accounts if row.outstanding.minor >= floor]
            _emit_board_customers(accounts, as_json)
            return
        board = service.board(as_of=as_of)
        if due_only:
            board = [row for row in board if row.next_step is not None]
        if min_amount is not None:
            floor = Money.parse(min_amount, runtime.settings.currency).minor
            board = [row for row in board if row.outstanding.minor >= floor]
    if not board:
        raise NoResultError("no open receivables match")
    if as_json:
        emit_json([row.to_json() for row in board], sys.stdout)
        return
    emit_table(
        ["INVOICE", "CUSTOMER", "DUE", "LATE", "OUTSTANDING", "BUCKET", "NEXT"],
        [
            [
                row.invoice_number,
                row.customer_code,
                _day(row.due_at),
                f"{row.days_overdue}d",
                row.outstanding.render(),
                row.bucket,
                _next(row),
            ]
            for row in board
        ],
        sys.stdout,
    )


@click.command("chase")
@click.argument("invoice_number")
@click.option("--note", default="", help="What was said, or how it was sent.")
@click.option("--json", "as_json", is_flag=True, help="Emit the chase as JSON.")
@click.pass_context
def chase_command(ctx: click.Context, invoice_number: str, note: str, as_json: bool) -> None:
    """Record the collections notice an invoice has earned."""
    with runtime_from(ctx) as runtime:
        chase = runtime.collections().chase(invoice_number, actor=runtime.settings.actor, note=note)
    if as_json:
        emit_json(chase.to_json(), sys.stdout)
        return
    click.echo(
        f"{chase.invoice_number}  {chase.step_code}  "
        f"{chase.days_overdue}d late  {chase.outstanding.render()} owed"
    )


@click.command("history")
@click.argument("invoice_number")
@click.option("--json", "as_json", is_flag=True, help="Emit the notices as JSON.")
@click.pass_context
def history_command(ctx: click.Context, invoice_number: str, as_json: bool) -> None:
    """Show the notices already sent about one invoice."""
    with runtime_from(ctx) as runtime:
        chases = runtime.collections().history(invoice_number)
    if not chases:
        raise NoResultError("nothing has been sent about that invoice")
    if as_json:
        emit_json([chase.to_json() for chase in chases], sys.stdout)
        return
    emit_table(
        ["WHEN", "STEP", "LATE", "OUTSTANDING", "ACTOR", "NOTE"],
        [
            [
                chase.chased_at,
                chase.step_code,
                f"{chase.days_overdue}d",
                chase.outstanding.render(),
                chase.actor,
                chase.note or "-",
            ]
            for chase in chases
        ],
        sys.stdout,
    )


def _day(stamp: str | None) -> str:
    return "-" if stamp is None else stamp[:10]


def _next(row: Receivable) -> str:
    if row.next_step is not None:
        return row.next_step
    if row.last_chased_at is not None:
        return "chased"
    return "waiting"


register(collections_group)


def _emit_board_customers(rows: list[CustomerBoardRow], as_json: bool) -> None:
    """One line per account: what is open, how late the oldest is, and what is waiting to go out.

    The notice count is the one column that makes the list a to-do rather than a balance: an
    account owing money with nothing due needs no call today, and one with two due needs two.
    """
    if as_json:
        emit_json([row.to_json() for row in rows], sys.stdout)
    elif rows:
        emit_table(
            ["CUSTOMER", "BILLS", "OUTSTANDING", "OLDEST", "NOTICES DUE", "LAST"],
            [
                [
                    row.customer_code,
                    str(row.invoices),
                    row.outstanding.render(),
                    f"{row.oldest_days}d",
                    str(row.due_notices),
                    (row.last_chased_at or "")[:10],
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no open receivables match")
