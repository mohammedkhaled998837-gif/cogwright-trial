"""`cogwright report`: the fleet, the sites, the accounts and the scorecards."""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_types import (
    AccountMonth,
    AccountYear,
    CustomerScorecard,
    FleetModel,
    SiteWork,
)
from cogwright.specs.errors import NoResultError

SITE_FLEET_BOARD = Board(
    build=lambda row: {
        "customer": row.customer_code,
        "site": row.site_code,
        "name": row.site_name,
        "units": row.units,
        "in_service": row.in_service,
        "jobs": row.jobs,
        "invoiced": row.invoiced.render(),
    },
    columns=(
        ("CUSTOMER", "customer"),
        ("SITE", "site"),
        ("NAME", "name"),
        ("UNITS", "units"),
        ("IN SERVICE", "in_service"),
        ("JOBS", "jobs"),
        ("INVOICED", "invoiced"),
    ),
    empty="no machine is on the books",
)


FLEET_STATUS_BOARD = Board(
    build=lambda row: {"status": row.status, "units": row.units, "sites": row.sites},
    columns=(("STATUS", "status"), ("UNITS", "units"), ("SITES", "sites")),
    empty="no machine is on the books",
)


@click.command("fleet")
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per model.",
)
@click.option(
    "--by-status",
    "by_status",
    is_flag=True,
    help="One line per status: in service, in the shop, stored or scrapped.",
)
@click.option(
    "--in-service-only",
    "in_service_only",
    is_flag=True,
    help="Only the models the shop still has machines in service for.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many models, by machines on the books.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def fleet_command(
    ctx: click.Context,
    by_site: bool,
    by_status: bool,
    in_service_only: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """The machines the shop looks after, per model, with the work and the money on them.

    A shop that services forty of one pump and one of another stocks for the forty. The
    invoiced column is what was actually billed, so a model with jobs and no bill is work in
    progress, which is a different fact from a model that earns nothing.
    """
    if by_status:
        with runtime_from(ctx) as runtime:
            counts = runtime.reports().fleet_by_status()
        if top is not None:
            counts = counts[: checked_top(top)]
        emit_board(FLEET_STATUS_BOARD, counts, as_json=as_json)
        return
    if by_site:
        with runtime_from(ctx) as runtime:
            places = runtime.reports().fleet_by_site()
        if in_service_only:
            places = [row for row in places if row.in_service > 0]
        if top is not None:
            places = places[: checked_top(top)]
        emit_board(SITE_FLEET_BOARD, places, as_json=as_json)
        return
    with runtime_from(ctx) as runtime:
        models = runtime.reports().fleet_by_model()
    if in_service_only:
        models = [row for row in models if row.in_service > 0]
    if top is not None:
        models = models[: checked_top(top)]
    _emit_fleet(models, as_json=as_json)


def _emit_fleet(rows: list[FleetModel], *, as_json: bool) -> None:
    """One line per model: the machines, how many still run, the jobs and what was billed."""
    if as_json:
        emit_json(
            [
                {
                    "manufacturer": row.manufacturer,
                    "model": row.model_code,
                    "units": row.units,
                    "in_service": row.in_service,
                    "jobs": row.jobs,
                    "invoiced": row.invoiced.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MAKER", "MODEL", "UNITS", "IN SERVICE", "JOBS", "INVOICED"],
            [
                [
                    row.manufacturer,
                    row.model_code,
                    str(row.units),
                    str(row.in_service),
                    str(row.jobs),
                    row.invoiced.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no machine is on the books")


@click.command("sites")
@click.option(
    "--open-only",
    "open_only",
    is_flag=True,
    help="Only the sites with a job still open.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many sites, by what was billed.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def sites_command(ctx: click.Context, open_only: bool, top: int | None, as_json: bool) -> None:
    """The jobs and the money on each site the shop serves, the biggest earner first.

    A site is the address a fitter drives to, so this is the view that says which one earns
    and which one only costs calls. The open jobs are counted apart from the total because
    they are the reason somebody is still going there.
    """
    with runtime_from(ctx) as runtime:
        sites = runtime.reports().work_by_site()
    if open_only:
        sites = [row for row in sites if row.open_jobs > 0]
    if top is not None:
        sites = sites[: checked_top(top)]
    _emit_sites(sites, as_json=as_json)


def _emit_sites(rows: list[SiteWork], *, as_json: bool) -> None:
    """One line per site: the account, the address, the jobs and what was billed."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "jobs": row.jobs,
                    "open_jobs": row.open_jobs,
                    "invoiced": row.invoiced.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "JOBS", "OPEN", "INVOICED"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    str(row.jobs),
                    str(row.open_jobs),
                    row.invoiced.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no site is on the books")


@click.command("accounts")
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the most recent this many months.",
)
@click.option(
    "--by-year",
    "by_year",
    is_flag=True,
    help="Add the months up into calendar years.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def accounts_command(ctx: click.Context, top: int | None, by_year: bool, as_json: bool) -> None:
    """Accounts opened each month, and how many of them were billed in that same month.

    Growth is accounts opened; a business is accounts billed. Reading the two on one line is
    the point: a month that opened five accounts and billed none is a month of quotes, and
    the share column says so at a glance.
    """
    if by_year:
        with runtime_from(ctx) as runtime:
            years = runtime.reports().accounts_by_year()
        if top is not None:
            years = years[: checked_top(top)]
        _emit_account_years(years, as_json=as_json)
        return
    with runtime_from(ctx) as runtime:
        months = runtime.reports().accounts_by_month()
    if top is not None:
        months = months[: checked_top(top)]
    _emit_account_months(months, as_json=as_json)


def _emit_account_years(rows: list[AccountYear], *, as_json: bool) -> None:
    """One line per year: new accounts, how many were billed, and the share."""
    if as_json:
        emit_json(
            [
                {
                    "year": row.period,
                    "accounts": row.accounts,
                    "billed": row.billed,
                    "billed_share": round(row.billed_share, 4),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["YEAR", "NEW ACCOUNTS", "BILLED", "BILLED SHARE"],
            [
                [
                    row.period,
                    str(row.accounts),
                    str(row.billed),
                    f"{row.billed_share * 100:.0f}%",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no account has been opened")


def _emit_account_months(rows: list[AccountMonth], *, as_json: bool) -> None:
    """One line per month: new accounts, how many were billed, and the share."""
    if as_json:
        emit_json(
            [
                {
                    "month": row.month,
                    "accounts": row.accounts,
                    "billed": row.billed,
                    "billed_share": round(row.billed_share, 4),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MONTH", "NEW ACCOUNTS", "BILLED", "BILLED SHARE"],
            [
                [
                    row.month,
                    str(row.accounts),
                    str(row.billed),
                    f"{row.billed_share * 100:.0f}%",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no account has been opened")


@click.command("customers")
@click.option(
    "--open-only",
    "open_only",
    is_flag=True,
    help="Only the accounts with a job still in the shop.",
)
@click.option(
    "--owing-only",
    "owing_only",
    is_flag=True,
    help="Only the accounts with money still owed.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the biggest this many accounts, by what they were billed.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def customers_command(
    ctx: click.Context,
    open_only: bool,
    owing_only: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """One line per account: the jobs it brought, what is still open, billed and owed.

    This is the view a manager keeps open on the phone: the account's work and its money on
    the same line, read from the same jobs and bills the other reports use, so it cannot
    disagree with them.
    """
    with runtime_from(ctx) as runtime:
        accounts = runtime.reports().customer_scorecards()
    if open_only:
        accounts = [row for row in accounts if row.open_jobs > 0]
    if owing_only:
        accounts = [row for row in accounts if row.owed.minor > 0]
    if top is not None:
        accounts = accounts[: checked_top(top)]
    _emit_scorecards(accounts, as_json=as_json)


def _emit_scorecards(rows: list[CustomerScorecard], *, as_json: bool) -> None:
    """One line per account: the name, the jobs, the open ones, billed and owed."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "name": row.customer_name,
                    "jobs": row.jobs,
                    "open_jobs": row.open_jobs,
                    "invoiced": row.invoiced.render(),
                    "owed": row.owed.render(),
                    "last_job_at": row.last_job_at,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "JOBS", "OPEN", "INVOICED", "OWED", "LAST JOB"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.jobs),
                    str(row.open_jobs),
                    row.invoiced.render(),
                    row.owed.render(),
                    row.last_job_at[:10],
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no account matches")
