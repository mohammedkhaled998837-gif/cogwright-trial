"""`cogwright report`: the machines and the work waiting on them."""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import checked_top, runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.condition import ModelCondition, SiteCondition
from cogwright.domain.report_types import ModelMaintenance, SiteMaintenance
from cogwright.specs.errors import NoResultError, UsageError


def register(group: click.Group) -> None:
    """Attach these reports to the report group."""
    for command in (maintenance_command, condition_command):
        group.add_command(command)


@click.command("maintenance")
@click.option(
    "--within",
    "within_hours",
    default=250.0,
    show_default=True,
    help="How many running hours ahead to look.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per unit.",
)
@click.option(
    "--by-model",
    "by_model",
    is_flag=True,
    help="One line per machine model instead of one line per unit.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the sites with the most units coming due.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def maintenance_command(
    ctx: click.Context,
    within_hours: float,
    by_site: bool,
    by_model: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Units whose next service falls due within a number of running hours."""
    with runtime_from(ctx) as runtime:
        service = runtime.reports()
        if by_site and by_model:
            raise UsageError("pick one board: --by-site or --by-model")
        if by_model:
            models = service.maintenance_by_model(within_hours=within_hours)
            if top is not None:
                models = models[: checked_top(top)]
            _emit_model_maintenance(models, as_json)
            return
        if by_site:
            places = service.maintenance_by_site(within_hours=within_hours)
            if top is not None:
                places = places[: checked_top(top)]
            _emit_site_maintenance(places, as_json)
            return
        rows = service.maintenance_due(within_hours=within_hours)
    if as_json:
        emit_json(
            [
                {
                    "serial": row.serial_number,
                    "tag": row.tag,
                    "customer": row.customer_code,
                    "running": row.running.render(),
                    "due_at": row.due_at.render(),
                    "remaining": row.remaining.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["SERIAL", "TAG", "CUSTOMER", "RUNNING", "DUE AT", "REMAINING"],
            [
                [
                    row.serial_number,
                    row.tag,
                    row.customer_code,
                    row.running.render(),
                    row.due_at.render(),
                    row.remaining.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no unit is due a service in that window", within=within_hours)


@click.command("condition")
@click.option("--days", default=30, show_default=True, help="How old a reading may get.")
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per customer.",
)
@click.option(
    "--by-model",
    "by_model",
    is_flag=True,
    help="One line per machine model instead of one line per customer.",
)
@click.option(
    "--top",
    "top",
    default=None,
    type=int,
    help="Only the rows with the most units at risk.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def condition_command(
    ctx: click.Context,
    days: int,
    by_site: bool,
    by_model: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Condition exposure by customer: units at risk, and units gone quiet."""
    with runtime_from(ctx) as runtime:
        service = runtime.conditions()
        if by_site and by_model:
            raise UsageError("pick one board: --by-site or --by-model")
        if by_model:
            models = service.by_model(days=days)
            if top is not None:
                models = models[: checked_top(top)]
            _emit_condition_models(models, as_json)
            return
        if by_site:
            places = service.by_site(days=days)
            if top is not None:
                places = places[: checked_top(top)]
            _emit_condition_sites(places, as_json)
            return
        rows = service.by_customer(days=days)
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "name": row.customer_name,
                    "monitored": row.monitored,
                    "at_risk": row.at_risk,
                    "at_alarm": row.at_alarm,
                    "quiet": row.quiet,
                    "at_risk_in_warranty": row.at_risk_in_warranty,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "MONITORED", "AT RISK", "AT ALARM", "QUIET", "IN WARRANTY"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.monitored),
                    str(row.at_risk),
                    str(row.at_alarm),
                    str(row.quiet),
                    str(row.at_risk_in_warranty),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no unit has a condition reading yet")


def _emit_model_maintenance(rows: list[ModelMaintenance], as_json: bool) -> None:
    """One line per model: how many units are coming due, and how soon the first one is.

    The site board plans a day of driving; this plans a parts order, because a model whose units
    fall due together is one campaign.
    """
    if as_json:
        emit_json(
            [
                {
                    "manufacturer": row.manufacturer,
                    "model": row.model_code,
                    "units": row.units,
                    "soonest": row.soonest_remaining.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MAKER", "MODEL", "UNITS", "SOONEST"],
            [
                [
                    row.manufacturer,
                    row.model_code,
                    str(row.units),
                    f"{row.soonest_remaining.as_decimal():.2f}",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no unit is due a service in that window")


def _emit_site_maintenance(rows: list[SiteMaintenance], as_json: bool) -> None:
    """One line per site: how many units are coming due, and how soon the first one is.

    A fitter's day is planned by site, so the site with three pumps due is one visit and the
    three sites with one each are three, which the per-unit list cannot say.
    """
    if as_json:
        emit_json([row.to_json() for row in rows], sys.stdout)
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "UNITS", "SOONEST"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    str(row.units),
                    f"{row.soonest_remaining.as_decimal():.2f}",
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no unit is due a service in that window")


def _emit_condition_models(rows: list[ModelCondition], as_json: bool) -> None:
    """One line per model: monitored, at risk, at alarm and quiet, worst first."""
    if as_json:
        emit_json(
            [
                {
                    "manufacturer": row.manufacturer,
                    "model": row.model_code,
                    "monitored": row.monitored,
                    "at_risk": row.at_risk,
                    "at_alarm": row.at_alarm,
                    "quiet": row.quiet,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MAKER", "MODEL", "MONITORED", "AT RISK", "AT ALARM", "QUIET"],
            [
                [
                    row.manufacturer,
                    row.model_code,
                    str(row.monitored),
                    str(row.at_risk),
                    str(row.at_alarm),
                    str(row.quiet),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no unit has a reading on record")


def _emit_condition_sites(rows: list[SiteCondition], as_json: bool) -> None:
    """One line per site: monitored, at risk, at alarm and quiet.

    A customer with three plants wants to know which one is the problem, and the
    customer-wide count averages the three into a figure nobody can act on.
    """
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "monitored": row.monitored,
                    "at_risk": row.at_risk,
                    "at_alarm": row.at_alarm,
                    "quiet": row.quiet,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "MONITORED", "AT RISK", "AT ALARM", "QUIET"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    str(row.monitored),
                    str(row.at_risk),
                    str(row.at_alarm),
                    str(row.quiet),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no unit has a condition reading")
