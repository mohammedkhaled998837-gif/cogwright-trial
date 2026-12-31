"""`cogwright report credits`: the credit notes the shop has issued.

A credit note is money given back on a bill that still stands, so the list carries the reason
beside the amount: a run of notes on one account is a conversation about the work.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json
from cogwright.specs.calendar import shop_date
from cogwright.specs.errors import NoResultError

MONTHS_BOARD = Board(
    build=lambda row: {
        "month": row.month,
        "notes": row.notes,
        "credited": row.credited.render(),
    },
    columns=(("MONTH", "month"), ("NOTES", "notes"), ("CREDITED", "credited")),
    empty="no credit notes in that window",
)

PERIODS_BOARD = Board(
    build=lambda row: {
        "period": row.period,
        "notes": row.notes,
        "credited": row.credited.render(),
    },
    columns=(("PERIOD", "period"), ("NOTES", "notes"), ("CREDITED", "credited")),
    empty="no credit notes in that window",
)

ACCOUNTS_BOARD = Board(
    build=lambda row: {
        "account": row.customer_code,
        "name": row.customer_name,
        "notes": row.notes,
        "credited": row.credited.render(),
    },
    columns=(
        ("ACCOUNT", "account"),
        ("NAME", "name"),
        ("NOTES", "notes"),
        ("CREDITED", "credited"),
    ),
    empty="no credit notes in that window",
)

REASONS_BOARD = Board(
    build=lambda row: {
        "reason": row.reason,
        "notes": row.notes,
        "credited": row.credited.render(),
    },
    columns=(("REASON", "reason"), ("NOTES", "notes"), ("CREDITED", "credited")),
    empty="no credit notes in that window",
)


def _credit_board(zone: str) -> Board:
    return Board(
        build=lambda row: {
            "when": shop_date(row.credited_at, zone),
            "invoice": row.invoice_number,
            "customer": row.customer_code,
            "amount": row.amount.render(),
            "reason": row.reason,
        },
        columns=(
            ("WHEN", "when"),
            ("BILL", "invoice"),
            ("ACCOUNT", "customer"),
            ("AMOUNT", "amount"),
            ("REASON", "reason"),
        ),
        empty="no credit notes in that window",
    )


def register(group: click.Group) -> None:
    """Attach the credit notes to the report group."""
    group.add_command(credits_command)


@click.command("credits")
@click.option(
    "--by-month",
    "by_month",
    is_flag=True,
    help="Add the notes up by the month the shop gave the money back.",
)
@click.option(
    "--by-quarter",
    "by_quarter",
    is_flag=True,
    help="Add the notes up by calendar quarter, from the months behind them.",
)
@click.option(
    "--by-year",
    "by_year",
    is_flag=True,
    help="Add the notes up by calendar year, from the months behind them.",
)
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="Add the notes up by the account the money went back to.",
)
@click.option(
    "--by-reason",
    "by_reason",
    is_flag=True,
    help="Add the notes up by the reason the shop gave.",
)
@click.option("--since", "since", default=None, help="Start of the window (YYYY-MM-DD).")
@click.option("--until", "until", default=None, help="End of the window, exclusive (YYYY-MM-DD).")
@click.option("--json", "as_json", is_flag=True, help="Emit the notes as JSON.")
@click.pass_context
def credits_command(
    ctx: click.Context,
    by_month: bool,
    by_quarter: bool,
    by_year: bool,
    by_customer: bool,
    by_reason: bool,
    since: str | None,
    until: str | None,
    as_json: bool,
) -> None:
    """The credit notes the shop has issued, newest first."""
    with runtime_from(ctx) as runtime:
        if by_month:
            months = runtime.reports().credit_months(since=since, until=until)
            if not months:
                raise NoResultError("no credit notes in that window")
            emit_board(MONTHS_BOARD, months, as_json=as_json)
            return
        if by_quarter or by_year:
            periods = (
                runtime.reports().credit_notes_by_quarter(since=since, until=until)
                if by_quarter
                else runtime.reports().credit_notes_by_year(since=since, until=until)
            )
            emit_board(PERIODS_BOARD, periods, as_json=as_json)
            return
        if by_customer:
            accounts = runtime.reports().credit_notes_by_customer(since=since, until=until)
            if not accounts:
                raise NoResultError("no credit notes in that window")
            emit_board(ACCOUNTS_BOARD, accounts, as_json=as_json)
            return
        if by_reason:
            reasons = runtime.reports().credit_reasons(since=since, until=until)
            if not reasons:
                raise NoResultError("no credit notes in that window")
            emit_board(REASONS_BOARD, reasons, as_json=as_json)
            return
        notes = runtime.reports().credit_notes(since=since, until=until)
    if not notes:
        raise NoResultError("no credit notes in that window")
    if as_json:
        emit_json(
            [
                {
                    "credited_at": note.credited_at,
                    "invoice": note.invoice_number,
                    "customer": note.customer_code,
                    "amount": note.amount.render(),
                    "reason": note.reason,
                }
                for note in notes
            ],
            sys.stdout,
        )
        return
    emit_board(_credit_board(runtime.clock.zone), notes, as_json=False)
