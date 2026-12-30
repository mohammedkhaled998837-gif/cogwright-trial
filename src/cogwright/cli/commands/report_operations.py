"""`cogwright report`: what the floor is doing."""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.commands.report_intake import intake_command
from cogwright.cli.commands.report_labour import labour_command
from cogwright.cli.commands.report_turnaround import turnaround_command
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_types import (
    CustomerWip,
    SiteWip,
    TechnicianWip,
)
from cogwright.specs.errors import NoResultError, UsageError


def register(group: click.Group) -> None:
    """Attach these reports to the report group."""
    for command in (
        wip_command,
        states_command,
        turnaround_command,
        intake_command,
        labour_command,
    ):
        group.add_command(command)


@click.command("wip")
@click.option(
    "--min-days",
    "min_days",
    default=None,
    type=int,
    help="Only jobs that have been open at least this many days.",
)
@click.option(
    "--priority",
    "priority",
    default=None,
    help="Only jobs at this priority.",
)
@click.option(
    "--by-customer",
    "by_customer",
    is_flag=True,
    help="One line per account instead of one line per job.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per job.",
)
@click.option(
    "--by-technician",
    "by_technician",
    is_flag=True,
    help="One line per technician instead of one line per job.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the accounts waiting longest, this many of them.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def wip_command(
    ctx: click.Context,
    min_days: int | None,
    priority: str | None,
    by_customer: bool,
    by_site: bool,
    by_technician: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Every open job, oldest first, with its ageing bucket."""
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if sum((by_customer, by_site, by_technician)) > 1:
            raise UsageError("pick one board: --by-customer, --by-site or --by-technician")
        if by_site:
            sites = service.wip_by_site()
            if min_days is not None:
                sites = [row for row in sites if row.oldest_days >= min_days]
            if top is not None:
                sites = sites[: checked_top(top)]
            _emit_site_wip(sites, as_json=as_json)
            return
        if by_technician:
            people = service.wip_by_technician()
            if min_days is not None:
                people = [row for row in people if row.oldest_days >= min_days]
            if top is not None:
                people = people[: checked_top(top)]
            _emit_technician_wip(people, as_json=as_json)
            return
        if by_customer:
            accounts = service.wip_by_customer()
            if min_days is not None:
                accounts = [row for row in accounts if row.oldest_days >= min_days]
            if top is not None:
                accounts = accounts[: checked_top(top)]
            _emit_wip_customers(accounts, as_json)
            return
        rows = service.work_in_progress()
        if min_days is not None:
            rows = [row for row in rows if row.days_open >= min_days]
        if priority is not None:
            rows = [row for row in rows if row.priority == priority.strip().lower()]
    if as_json:
        emit_json(
            [
                {
                    "number": row.number,
                    "state": row.state,
                    "priority": row.priority,
                    "customer": row.customer_code,
                    "serial": row.serial_number,
                    "days_open": row.days_open,
                    "bucket": row.bucket,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["NUMBER", "STATE", "PRIORITY", "CUSTOMER", "SERIAL", "DAYS", "AGE"],
            [
                [
                    row.number,
                    row.state,
                    row.priority,
                    row.customer_code,
                    row.serial_number,
                    str(row.days_open),
                    row.bucket,
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no open work orders match")


@click.command("states")
@click.option(
    "--by-priority",
    "by_priority",
    is_flag=True,
    help="Split each state's count by the priority the job was opened at.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site, with the count in each state.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the counts as JSON.")
@click.pass_context
def states_command(ctx: click.Context, by_priority: bool, by_site: bool, as_json: bool) -> None:
    """How many jobs sit in each state, per priority or per site."""
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if by_site:
            places = service.state_counts_by_site()
            if not places:
                raise NoResultError("no work orders yet")
            states = sorted({state for row in places for state in row.states})
            board = Board(
                columns=(
                    ("CUSTOMER", "customer"),
                    ("SITE", "site"),
                    ("NAME", "name"),
                    *[(state.upper(), state) for state in states],
                    ("TOTAL", "total"),
                ),
                empty="no work orders yet",
                build=lambda row: {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    **row.states,
                    "total": sum(row.states.values()),
                },
            )
            emit_board(board, places, as_json=as_json)
            return
        if by_priority:
            _emit_states_by_priority(service.state_counts_by_priority(), as_json)
            return
        counts = service.state_counts()
    if as_json:
        emit_json(counts, sys.stdout)
    elif counts:
        emit_table(
            ["STATE", "JOBS"],
            [[state, str(total)] for state, total in counts.items()],
            sys.stdout,
        )
    if not counts:
        raise NoResultError("no work orders yet")


def _emit_wip_customers(rows: list[CustomerWip], as_json: bool) -> None:
    """One line per account: how many jobs are open, the oldest, and how many wait on parts.

    The parts count is printed because a job waiting on a part is a different delay from one
    waiting on a fitter, and the two are fixed by different people.
    """
    if as_json:
        emit_json([row.to_json() for row in rows], sys.stdout)
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "JOBS", "OLDEST", "AGE", "ON PARTS"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.jobs),
                    f"{row.oldest_days}d",
                    row.oldest_bucket,
                    str(row.waiting_on_parts),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no open work orders match")


def _emit_states_by_priority(counts: dict[str, dict[str, int]], as_json: bool) -> None:
    """One line per state: how many jobs at each priority, and the total.

    The priorities are the ones the shop actually uses, sorted by name so two runs of the
    report print the same columns, and the total is printed because that is the figure the
    flat report gives and the two must agree.
    """
    if as_json:
        emit_json(counts, sys.stdout)
    elif counts:
        priorities = sorted({priority for row in counts.values() for priority in row})
        emit_table(
            ["STATE", *(priority.upper() for priority in priorities), "TOTAL"],
            [
                [
                    state,
                    *(str(row.get(priority, 0)) for priority in priorities),
                    str(sum(row.values())),
                ]
                for state, row in counts.items()
            ],
            sys.stdout,
        )
    if not counts:
        raise NoResultError("no work orders yet")


def _emit_technician_wip(rows: list[TechnicianWip], *, as_json: bool) -> None:
    """One line per technician: the open jobs, the hours booked and the oldest one's age."""
    if as_json:
        emit_json(
            [
                {
                    "technician": row.technician,
                    "jobs": row.jobs,
                    "hours": row.hours,
                    "oldest_days": row.oldest_days,
                    "oldest_bucket": row.oldest_bucket,
                    "waiting_on_parts": row.waiting_on_parts,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["TECHNICIAN", "JOBS", "HOURS", "OLDEST", "BUCKET", "ON PARTS"],
            [
                [
                    row.technician,
                    str(row.jobs),
                    f"{row.hours:.2f}",
                    str(row.oldest_days),
                    row.oldest_bucket,
                    str(row.waiting_on_parts),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no job is open")


def _emit_site_wip(rows: list[SiteWip], *, as_json: bool) -> None:
    """One line per site: the open jobs, the oldest one's age and the parts it waits on."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "jobs": row.jobs,
                    "oldest_days": row.oldest_days,
                    "oldest_bucket": row.oldest_bucket,
                    "waiting_on_parts": row.waiting_on_parts,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "JOBS", "OLDEST", "BUCKET", "ON PARTS"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    str(row.jobs),
                    str(row.oldest_days),
                    row.oldest_bucket,
                    str(row.waiting_on_parts),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no open work orders match")
