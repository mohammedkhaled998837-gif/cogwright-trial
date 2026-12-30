"""The credit report: how much room each account has left.

A credit limit is only worth setting if someone can see who is close to it. The report
prints the limit, what is open now and the headroom between them, tightest first, so the
account that needs a decision today is the first line.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_money_types_chase import CreditBand
from cogwright.specs.errors import NoResultError
from cogwright.specs.money import Money


def register(group: click.Group) -> None:
    """Attach the credit report to the report group."""
    group.add_command(credit_command)


def _emit_bands(rows: list[CreditBand], as_json: bool) -> None:
    """One line per band: how many accounts, and how much of the shop's exposure sits there.

    The bands are printed worst first because that is the order a decision is made in, and an
    empty band is left out: a report that printed "over limit: 0" every month would train the
    reader to skim past the one month it was not zero.
    """
    if as_json:
        emit_json(
            [
                {
                    "band": row.band,
                    "accounts": row.accounts,
                    "limit": row.limit.render(),
                    "open_balance": row.open_balance.render(),
                    "headroom": row.headroom.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["BAND", "ACCOUNTS", "LIMIT", "OPEN", "HEADROOM"],
            [
                [
                    row.band,
                    str(row.accounts),
                    row.limit.render(),
                    row.open_balance.render(),
                    row.headroom.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no account has a credit limit")


@click.command("credit")
@click.option(
    "--over-only",
    "over_only",
    is_flag=True,
    help="Only accounts that already owe more than their limit.",
)
@click.option(
    "--headroom-below",
    "headroom_below",
    default=None,
    help="Only accounts with less room than this left, in the shop's currency.",
)
@click.option(
    "--by-band",
    "by_band",
    is_flag=True,
    help="Add the accounts up by how much of their limit they have used.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many accounts, by open balance.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def credit_command(
    ctx: click.Context,
    over_only: bool,
    headroom_below: str | None,
    by_band: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Each account's open balance against its credit limit, tightest headroom first."""
    with runtime_from(ctx) as runtime:
        reports = runtime.reports()
        if by_band:
            _emit_bands(reports.credit_bands(over_only=over_only), as_json)
            return
        rows = reports.credit_positions(over_only=over_only)
        if headroom_below is not None:
            ceiling = Money.parse(headroom_below, runtime.settings.currency).minor
            rows = [row for row in rows if row.headroom.minor < ceiling]
        if top is not None:
            # The biggest exposures, not the tightest headroom: the list already comes
            # tightest first, which is a different question from who owes the most.
            rows = sorted(rows, key=lambda row: (-row.open_balance.minor, row.customer_code))[
                : checked_top(top)
            ]
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "name": row.customer_name,
                    "limit": row.limit.render(),
                    "open_balance": row.open_balance.render(),
                    "headroom": row.headroom.render(),
                    "open_invoices": row.open_invoices,
                    "over_limit": row.over_limit,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "LIMIT", "OPEN", "HEADROOM", "BILLS", "OVER"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    row.limit.render(),
                    row.open_balance.render(),
                    row.headroom.render(),
                    str(row.open_invoices),
                    "yes" if row.over_limit else "",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        if over_only:
            raise NoResultError("no account is over its limit")
        if headroom_below is not None:
            raise NoResultError("no account is that close to its limit")
        raise NoResultError("no account has a credit limit")
