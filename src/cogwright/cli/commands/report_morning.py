"""`cogwright report morning` and `week`: the two standing reads of the book."""

from __future__ import annotations

import sys
from datetime import timedelta

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.clock import to_iso
from cogwright.specs.money import Money


@click.command("morning")
@click.option("--json", "as_json", is_flag=True, help="Emit the screen as JSON.")
@click.pass_context
def morning_command(ctx: click.Context, as_json: bool) -> None:
    """The five figures an operator needs before opening anything else.

    Each one is read from the report that owns it - the ageing board, the overdue list, the
    job board, the shelf and the open quotations - so this screen can never disagree with the
    report it summarises. A shop with nothing to do gets a screen of zeroes rather than a
    refusal: the answer "nothing is wrong" is the useful answer at eight in the morning.
    """
    with runtime_from(ctx) as runtime:
        reports = runtime.reports()
        board = reports.aging_board()
        overdue = reports.overdue_invoices()
        jobs = reports.work_in_progress()
        parts = [row for row in reports.stock() if row.below_reorder]
        quotes = reports.open_quotations()
        currency = runtime.settings.currency
        owed = Money(sum(row.outstanding.minor for row in board), currency)
        late = Money(sum(row.due.minor for row in overdue), currency)
        waiting = Money(sum(row.total.minor for row in quotes), currency)
    payload: dict[str, str | int] = {
        "owed": owed.render(),
        "overdue_bills": len(overdue),
        "overdue": late.render(),
        "open_jobs": len(jobs),
        "oldest_job_days": max((row.days_open for row in jobs), default=0),
        "parts_below_reorder": len(parts),
        "quotes_waiting": len(quotes),
        "quotes_waiting_value": waiting.render(),
    }
    if as_json:
        emit_json(payload, sys.stdout)
        return
    emit_table(
        ["LINE", "FIGURE"],
        [
            ["owed now", str(payload["owed"])],
            ["overdue", f"{payload['overdue_bills']} bills, {payload['overdue']}"],
            ["open jobs", f"{payload['open_jobs']}, oldest {payload['oldest_job_days']}d"],
            ["parts below reorder", str(payload["parts_below_reorder"])],
            [
                "quotes waiting",
                f"{payload['quotes_waiting']}, {payload['quotes_waiting_value']}",
            ],
        ],
        sys.stdout,
    )


@click.command("week")
@click.option("--days", default=7, show_default=True, help="How many days back to count.")
@click.option("--json", "as_json", is_flag=True, help="Emit the week as JSON.")
@click.pass_context
def week_command(ctx: click.Context, days: int, as_json: bool) -> None:
    """What happened in the last few days: the till, the bills and the jobs taken in.

    The three figures are read from the cash report, the revenue report and the job board, so
    the week screen can never disagree with them. A quiet week prints zeroes rather than a
    refusal, because "nothing happened" is the answer a Monday morning question expects.
    """
    with runtime_from(ctx) as runtime:
        reports = runtime.reports()
        start = to_iso(runtime.clock.now() - timedelta(days=days))[:10]
        taken = reports.cash_by_day(since=start)
        issued = reports.revenue_by_customer(since=start)
        intake = reports.jobs_opened(days=days)
        currency = runtime.settings.currency
        received = Money(sum(row.received.minor for row in taken), currency)
        refunded = Money(sum(row.refunded.minor for row in taken), currency)
        invoiced = Money(sum(row.invoiced.minor for row in issued), currency)
    payload: dict[str, str | int] = {
        "days": days,
        "received": received.render(),
        "refunded": refunded.render(),
        "net": Money(received.minor - refunded.minor, currency).render(),
        "bills": sum(row.invoices for row in issued),
        "invoiced": invoiced.render(),
        "jobs_opened": intake.jobs,
        "urgent": intake.urgent,
    }
    if as_json:
        emit_json(payload, sys.stdout)
        return
    emit_table(
        ["LINE", "FIGURE"],
        [
            ["taken", str(payload["received"])],
            ["given back", str(payload["refunded"])],
            ["net cash", str(payload["net"])],
            ["bills issued", f"{payload['bills']}, {payload['invoiced']}"],
            ["jobs opened", f"{payload['jobs_opened']}, {payload['urgent']} urgent"],
        ],
        sys.stdout,
    )
