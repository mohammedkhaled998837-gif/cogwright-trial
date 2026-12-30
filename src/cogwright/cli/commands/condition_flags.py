"""Which units need attention: the ones at risk, and the ones nobody has measured."""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.condition_levels import ConditionLevel, level_of
from cogwright.specs.errors import NoResultError


def register(group: click.Group) -> None:
    """Attach the flagging commands to the condition group."""
    for command in (stale_command, status_command):
        group.add_command(command)


@click.command("stale")
@click.option("--days", default=30, show_default=True, help="How old a reading may get.")
@click.option("--json", "as_json", is_flag=True, help="Emit the units as JSON.")
@click.pass_context
def stale_command(ctx: click.Context, days: int, as_json: bool) -> None:
    """Monitored units whose newest reading is older than --days."""
    with runtime_from(ctx) as runtime:
        units = runtime.conditions().stale(days)
    if as_json:
        emit_json(
            [
                {
                    "serial": item.serial_number,
                    "customer": item.customer_code,
                    "level": item.level.value,
                    "newest": max(reading.taken_at for reading in item.readings),
                }
                for item in units
            ],
            sys.stdout,
        )
    elif units:
        emit_table(
            ["SERIAL", "CUSTOMER", "LEVEL", "NEWEST READING"],
            [
                [
                    item.serial_number,
                    item.customer_code,
                    item.level.value,
                    max(reading.taken_at for reading in item.readings)[:10],
                ]
                for item in units
            ],
            sys.stdout,
        )
    if not units:
        raise NoResultError("every monitored unit has a recent reading", days=days)


@click.command("status")
@click.option("--json", "as_json", is_flag=True, help="Emit the flagged units as JSON.")
@click.pass_context
def status_command(ctx: click.Context, as_json: bool) -> None:
    """Units whose latest readings reach alert or alarm."""
    with runtime_from(ctx) as runtime:
        flagged = runtime.conditions().flagged_units()
    if as_json:
        emit_json(
            [
                {
                    "serial": item.serial_number,
                    "customer": item.customer_code,
                    "level": item.level.value,
                    "readings": [
                        {
                            "kind": reading.kind.value,
                            "value": reading.value(),
                            "level": level_of(reading).value,
                        }
                        for reading in item.readings
                    ],
                }
                for item in flagged
            ],
            sys.stdout,
        )
    elif flagged:
        emit_table(
            ["SERIAL", "CUSTOMER", "LEVEL", "KINDS AT RISK"],
            [
                [
                    item.serial_number,
                    item.customer_code,
                    item.level.value,
                    ", ".join(
                        reading.kind.value
                        for reading in item.readings
                        if level_of(reading) is not ConditionLevel.NORMAL
                    ),
                ]
                for item in flagged
            ],
            sys.stdout,
        )
    if not flagged:
        raise NoResultError("no unit is at alert or alarm")
