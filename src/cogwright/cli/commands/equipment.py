"""`cogwright equipment`: models, serialised units, meters and statuses."""

from __future__ import annotations

import sys

import click

from cogwright.cli.commands import equipment_history, equipment_units
from cogwright.cli.commands.equipment_format import _emit_model, _hundredths
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.enums import UnitStatus
from cogwright.specs.errors import NoResultError
from cogwright.specs.hours import Hours

STATUSES = [member.value for member in UnitStatus]


@click.group("equipment")
def equipment_group() -> None:
    """Manage equipment models and the units built to them."""


@equipment_group.command("model-register")
@click.option("--manufacturer", required=True, help="Nameplate manufacturer.")
@click.option("--model-code", required=True, help="Manufacturer's model code.")
@click.option(
    "--service-interval",
    required=True,
    help="Service interval in hours, for example 4000 or 4000.5.",
)
@click.option("--power-watts", default=0, show_default=True, help="Rated shaft power in watts.")
@click.option(
    "--speed-rpm", default=0, show_default=True, help="Rated speed in revolutions per minute."
)
@click.option("--bore-mm", default="0", show_default=True, help="Bearing bore in millimetres.")
@click.option("--json", "as_json", is_flag=True, help="Emit the created record as JSON.")
@click.pass_context
def model_register_command(
    ctx: click.Context,
    manufacturer: str,
    model_code: str,
    service_interval: str,
    power_watts: int,
    speed_rpm: int,
    bore_mm: str,
    as_json: bool,
) -> None:
    """Register a manufacturer's model and its service interval."""
    with runtime_from(ctx) as runtime:
        model = runtime.equipment().register_model(
            actor=runtime.settings.actor,
            manufacturer=manufacturer,
            model_code=model_code,
            service_interval=Hours.parse(service_interval),
            rated_power_watts=power_watts,
            rated_speed_rpm=speed_rpm,
            bearing_bore_hundredths_mm=_hundredths(bore_mm),
        )
    _emit_model(model, as_json)


@equipment_group.command("model-list")
@click.option("--limit", default=100, show_default=True, help="Maximum rows to return.")
@click.option("--json", "as_json", is_flag=True, help="Emit the listing as JSON.")
@click.pass_context
def model_list_command(ctx: click.Context, limit: int, as_json: bool) -> None:
    """List registered models, ordered by model code."""
    with runtime_from(ctx) as runtime:
        models = runtime.equipment().models(limit=limit)
    if as_json:
        emit_json([model.to_json() for model in models], sys.stdout)
    elif models:
        emit_table(
            ["MODEL CODE", "MANUFACTURER", "POWER W", "SPEED RPM", "SERVICE INTERVAL"],
            [
                [
                    model.model_code,
                    model.manufacturer,
                    str(model.rated_power_watts),
                    str(model.rated_speed_rpm),
                    model.service_interval.render(),
                ]
                for model in models
            ],
            sys.stdout,
        )
    if not models:
        raise NoResultError("no equipment models are registered yet")


equipment_units.register(equipment_group)

equipment_history.register(equipment_group)
