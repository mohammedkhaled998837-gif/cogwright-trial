"""`cogwright customer statement`: what one account was billed, paid and owes."""

from __future__ import annotations

import csv
import os
import sys
from pathlib import Path
from typing import Any

import click

from cogwright.cli.commands.customer import customer_group
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_lines, emit_table
from cogwright.cli.targets import refuse_existing
from cogwright.specs.clock import day_of, from_iso
from cogwright.specs.errors import NoResultError, StorageError
from cogwright.specs.money import Money


@customer_group.command("statement")
@click.argument("reference")
@click.option("--since", default=None, help="Only movements from this date (YYYY-MM-DD).")
@click.option(
    "--as-of",
    "as_of",
    default=None,
    help="Read the account as it stood at the end of this date (YYYY-MM-DD).",
)
@click.option(
    "--until",
    "until",
    default=None,
    help="Only movements before this date (YYYY-MM-DD), exclusive.",
)
@click.option(
    "--to",
    "target",
    default=None,
    type=click.Path(path_type=Path),
    help="Write the statement to this CSV file instead of printing a table.",
)
@click.option(
    "--force",
    "force",
    is_flag=True,
    help="Replace the file if one is already at that path.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the statement as JSON.")
@click.pass_context
def statement_command(
    ctx: click.Context,
    reference: str,
    since: str | None,
    as_of: str | None,
    until: str | None,
    target: Path | None,
    force: bool,
    as_json: bool,
) -> None:
    """Show everything that moved money on one account, with a running balance."""
    with runtime_from(ctx) as runtime:
        customers = runtime.customers()
        customer = (
            customers.get(reference)
            if reference.startswith("cus_")
            else customers.by_code(reference)
        )
        zone = runtime.clock.zone
        statement = runtime.statements().statement(
            customer.id, since=since, as_of=as_of, until=until
        )
    if as_json:
        emit_json(statement.to_json(), sys.stdout)
        return
    if not statement.lines:
        raise NoResultError("nothing has moved on that account")
    if target is not None:
        refuse_existing(target, force=force)
        _write_statement(statement, target, zone)
        return
    emit_table(
        ["WHEN", "KIND", "REFERENCE", "DEBIT", "CREDIT", "BALANCE"],
        [
            [
                day_of(from_iso(line.when), zone).isoformat(),
                line.kind,
                line.reference,
                line.debit.render() if line.debit.minor else "",
                line.credit.render() if line.credit.minor else "",
                line.balance.render(),
            ]
            for line in statement.lines
        ],
        sys.stdout,
    )
    click.echo(
        f"opened {statement.opening.render()}  invoiced {statement.invoiced.render()}  "
        f"paid {statement.paid.render()}  owing {statement.outstanding.render()}"
    )
    # A statement read over a window says which window: a balance is only meaningful inside
    # the days it was drawn from, and the reader has to know them to check it.
    if statement.since is not None or statement.until is not None:
        click.echo(
            f"window {statement.since or 'the first movement'} to {statement.until or 'today'}"
        )
    # The two lines a customer querying a balance asks about, printed only when they happened.
    if statement.write_offs or statement.recoveries:
        click.echo(
            f"written off {statement.given_up_money.render()} on {statement.write_offs} bill(s)"
            f"  recovered {statement.came_back_money.render()} on {statement.recoveries}"
        )


def _write_statement(statement: Any, target: Path, zone: str) -> None:
    """Write the statement as CSV, with the opening balance and the totals beneath it.

    Written beside the target and renamed into place, so a failure halfway leaves no file that
    looks like a complete statement.
    """
    temporary = target.with_name(f".{target.name}.writing")
    rows = [
        {
            "when": day_of(from_iso(line.when), zone).isoformat(),
            "kind": line.kind,
            "reference": line.reference,
            "debit": line.debit.render() if line.debit.minor else "",
            "credit": line.credit.render() if line.credit.minor else "",
            "balance": line.balance.render(),
        }
        for line in statement.lines
    ]
    columns = ("when", "kind", "reference", "debit", "credit", "balance")
    try:
        with temporary.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(columns), lineterminator="\n")
            writer.writeheader()
            writer.writerow(
                {
                    "when": "opening",
                    "kind": "",
                    "reference": statement.customer_code,
                    "debit": "",
                    "credit": "",
                    "balance": statement.opening.render(),
                }
            )
            writer.writerows(rows)
            writer.writerow(
                {
                    "when": "total",
                    "kind": "",
                    "reference": statement.customer_code,
                    "debit": sum(
                        (line.debit for line in statement.lines),
                        Money.zero(statement.currency),
                    ).render(),
                    "credit": sum(
                        (line.credit for line in statement.lines),
                        Money.zero(statement.currency),
                    ).render(),
                    "balance": statement.outstanding.render(),
                }
            )
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(target)
    except OSError as failure:
        temporary.unlink(missing_ok=True)
        raise StorageError(
            "could not write the statement", path=str(target), reason=str(failure)
        ) from failure
    emit_lines([f"wrote the statement for {statement.customer_code} to {target}"], sys.stdout)


customer_group.add_command(statement_command)
