"""`cogwright equipment`: the serialised machines and their readings."""

from __future__ import annotations

import sys
from typing import cast

import click

from cogwright.cli.commands.equipment_format import _emit_unit, _iso_date
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.enums import UnitStatus, parse_enum
from cogwright.specs.errors import NoResultError
from cogwright.specs.hours import Hours

STATUSES = [member.value for member in UnitStatus]


def register(group: click.Group) -> None:
    """Attach the unit commands to the equipment group."""
    for command in (
        unit_register_command,
        unit_show_command,
        unit_meter_command,
        unit_status_command,
        unit_list_command,
        service_due_command,
        warranty_ending_command,
        service_soon_command,
    ):
        group.add_command(command)


@click.command("service-soon")
@click.option(
    "--hours",
    default=200,
    show_default=True,
    type=int,
    help="How many running hours ahead to look.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the units as JSON.")
@click.pass_context
def service_soon_command(ctx: click.Context, hours: int, as_json: bool) -> None:
    """The units whose next service falls inside the next so many running hours."""
    with runtime_from(ctx) as runtime:
        due = runtime.equipment().services_due_within(hours=hours)
    if not due:
        raise NoResultError("no unit is that close to a service")
    if as_json:
        emit_json(due, sys.stdout)
        return
    emit_table(
        ["SERIAL", "RUNNING", "NEXT SERVICE", "HOURS LEFT"],
        [
            [
                str(row["serial_number"]),
                str(row["running"]),
                str(row["next_service"]),
                str(row["remaining"]),
            ]
            for row in due
        ],
        sys.stdout,
    )


@click.command("warranty-ending")
@click.option(
    "--days",
    default=90,
    show_default=True,
    type=int,
    help="How many days ahead to look, counted in the shop's calendar.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="One line per site instead of one line per unit.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the units as JSON.")
@click.pass_context
def warranty_ending_command(ctx: click.Context, days: int, by_site: bool, as_json: bool) -> None:
    """The units whose warranty runs out inside the window, soonest first."""
    with runtime_from(ctx) as runtime:
        equipment = runtime.equipment()
        if by_site:
            places = equipment.warranties_ending_by_site(within_days=days)
            if not places:
                raise NoResultError("no warranty ends in that window")
            if as_json:
                emit_json(places, sys.stdout)
                return
            emit_table(
                ["SITE", "UNITS", "SOONEST", "SERIALS"],
                [
                    [
                        str(row["site_code"]),
                        str(row["units"]),
                        str(row["soonest_ends_on"]),
                        ", ".join(str(serial) for serial in cast("list[str]", row["serials"])),
                    ]
                    for row in places
                ],
                sys.stdout,
            )
            return
        ending = equipment.warranties_ending(within_days=days)
    if not ending:
        raise NoResultError("no warranty ends in that window")
    if as_json:
        emit_json(ending, sys.stdout)
        return
    emit_table(
        ["SERIAL", "TAG", "SITE", "WARRANTY ENDS"],
        [[row["serial_number"], row["tag"], row["site_code"], row["ends_on"]] for row in ending],
        sys.stdout,
    )


@click.command("unit-list")
@click.option("--site", "site_code", default=None, help="Only the machines at this site code.")
@click.option("--json", "as_json", is_flag=True, help="Emit the register as JSON.")
@click.pass_context
def unit_list_command(ctx: click.Context, site_code: str | None, as_json: bool) -> None:
    """The unit register: every machine, with the site it stands at."""
    with runtime_from(ctx) as runtime:
        rows = runtime.equipment().unit_register(site_code=site_code)
    if not rows:
        raise NoResultError("no unit is on the books")
    if as_json:
        emit_json(rows, sys.stdout)
        return
    emit_table(
        ["SERIAL", "TAG", "SITE", "STATUS", "RUNNING"],
        [
            [
                str(row["serial_number"]),
                str(row["tag"]),
                str(row["site_code"]),
                str(row["status"]),
                str(row["running"]),
            ]
            for row in rows
        ],
        sys.stdout,
    )


@click.command("unit-register")
@click.option("--model", "model_code", required=True, help="Model code of the unit.")
@click.option("--site", "site_id", required=True, help="Site id the unit is installed at.")
@click.option("--serial", "serial_number", required=True, help="Serial number from the nameplate.")
@click.option("--tag", default="", help="Plant tag or asset number used on site.")
@click.option("--commissioned", default=None, help="Commissioning date, ISO 8601 (YYYY-MM-DD).")
@click.option("--warranty-months", default=0, show_default=True, help="Warranty length in months.")
@click.option("--json", "as_json", is_flag=True, help="Emit the created record as JSON.")
@click.pass_context
def unit_register_command(
    ctx: click.Context,
    model_code: str,
    site_id: str,
    serial_number: str,
    tag: str,
    commissioned: str | None,
    warranty_months: int,
    as_json: bool,
) -> None:
    """Register one serialised unit at a site."""
    with runtime_from(ctx) as runtime:
        equipment = runtime.equipment()
        model = equipment.model_by_code(model_code)
        unit = equipment.register_unit(
            actor=runtime.settings.actor,
            model_id=model.id,
            site_id=site_id,
            serial_number=serial_number,
            tag=tag,
            commissioned_at=_iso_date(commissioned),
            warranty_months=warranty_months,
        )
    _emit_unit(unit, as_json)


@click.command("unit-show")
@click.argument("serial_number")
@click.option("--json", "as_json", is_flag=True, help="Emit the record as JSON.")
@click.pass_context
def unit_show_command(ctx: click.Context, serial_number: str, as_json: bool) -> None:
    """Show one unit by serial number."""
    with runtime_from(ctx) as runtime:
        unit = runtime.equipment().unit_by_serial(serial_number)
    _emit_unit(unit, as_json)


@click.command("unit-meter")
@click.argument("serial_number")
@click.option("--hours", required=True, help="New running-hour meter reading.")
@click.option("--json", "as_json", is_flag=True, help="Emit the updated record as JSON.")
@click.pass_context
def unit_meter_command(ctx: click.Context, serial_number: str, hours: str, as_json: bool) -> None:
    """Record a running-hour meter reading."""
    with runtime_from(ctx) as runtime:
        equipment = runtime.equipment()
        unit = equipment.unit_by_serial(serial_number)
        updated = equipment.record_running_hours(
            unit.id, actor=runtime.settings.actor, reading=Hours.parse(hours)
        )
    _emit_unit(updated, as_json)


@click.command("unit-status")
@click.argument("serial_number")
@click.option(
    "--status", "status_text", required=True, type=click.Choice(STATUSES), help="New status."
)
@click.option("--json", "as_json", is_flag=True, help="Emit the updated record as JSON.")
@click.pass_context
def unit_status_command(
    ctx: click.Context, serial_number: str, status_text: str, as_json: bool
) -> None:
    """Move a unit to another status."""
    with runtime_from(ctx) as runtime:
        equipment = runtime.equipment()
        unit = equipment.unit_by_serial(serial_number)
        updated = equipment.change_status(
            unit.id,
            actor=runtime.settings.actor,
            status=parse_enum(UnitStatus, status_text, field="status"),
        )
    _emit_unit(updated, as_json)


@click.command("service-due")
@click.argument("serial_number")
@click.option("--json", "as_json", is_flag=True, help="Emit the answer as JSON.")
@click.pass_context
def service_due_command(ctx: click.Context, serial_number: str, as_json: bool) -> None:
    """Show when the next service falls due for a unit."""
    with runtime_from(ctx) as runtime:
        equipment = runtime.equipment()
        unit = equipment.unit_by_serial(serial_number)
        remaining = equipment.service_remaining(unit.id)
        due_at = equipment.service_due_at(unit.id)
    payload = {
        "serial_number": unit.serial_number,
        "running": unit.running.to_json(),
        "service_due_at": due_at.to_json(),
        "remaining": remaining.to_json(),
    }
    if as_json:
        emit_json(payload, sys.stdout)
    else:
        emit_table(
            ["FIELD", "VALUE"],
            [
                ["serial", unit.serial_number],
                ["running", unit.running.render()],
                ["due at", due_at.render()],
                ["remaining", remaining.render()],
            ],
            sys.stdout,
        )
