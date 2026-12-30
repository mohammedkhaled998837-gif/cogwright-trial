"""`cogwright condition`: condition readings and the units they flag."""

from __future__ import annotations

import sys

import click

from cogwright.cli.commands import condition_flags
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_lines, emit_table
from cogwright.domain.condition import level_of
from cogwright.specs.enums import MeasurementKind, parse_enum
from cogwright.specs.errors import NoResultError
from cogwright.specs.records.condition import ConditionReading

KINDS = [member.value for member in MeasurementKind]


@click.group("condition")
def condition_group() -> None:
    """Record vibration, temperature and runout readings."""


@condition_group.command("record")
@click.argument("serial_number")
@click.option(
    "--kind", "kind_text", required=True, type=click.Choice(KINDS), help="What was measured."
)
@click.option(
    "--value", "value", required=True, help="The reading in its own unit, for example 4.5 mm/s."
)
@click.option("--on", "taken_at", required=True, help="The day of the reading.")
@click.option("--tool", "tool_serial", default=None, help="Serial of the instrument used.")
@click.option(
    "--work-order",
    "work_order",
    default=None,
    help="Number of the job the reading was taken under.",
)
@click.option("--note", default="", help="Anything worth recording about the conditions.")
@click.option("--json", "as_json", is_flag=True, help="Emit the reading as JSON.")
@click.pass_context
def record_command(
    ctx: click.Context,
    serial_number: str,
    kind_text: str,
    value: str,
    taken_at: str,
    tool_serial: str | None,
    work_order: str | None,
    note: str,
    as_json: bool,
) -> None:
    """Record one condition reading against a unit."""
    with runtime_from(ctx) as runtime:
        service = runtime.conditions()
        unit = runtime.equipment().unit_by_serial(serial_number)
        order = None if work_order is None else runtime.work_orders().by_number(work_order)
        reading = service.record_reading(
            unit.id,
            actor=runtime.settings.actor,
            kind=parse_enum(MeasurementKind, kind_text, field="kind"),
            value_milli=_milli(value),
            taken_at=_day(taken_at),
            tool_serial=tool_serial,
            work_order_id=None if order is None else order.id,
            note=note,
        )
    _emit_reading(reading, as_json)


@condition_group.command("history")
@click.argument("serial_number")
@click.option(
    "--kind",
    "kind_text",
    default=None,
    type=click.Choice(KINDS),
    help="Only this kind of measurement.",
)
@click.option("--limit", default=50, show_default=True, help="Maximum rows to return.")
@click.option("--json", "as_json", is_flag=True, help="Emit the readings as JSON.")
@click.pass_context
def history_command(
    ctx: click.Context,
    serial_number: str,
    kind_text: str | None,
    limit: int,
    as_json: bool,
) -> None:
    """Show the readings recorded for a unit, newest first."""
    with runtime_from(ctx) as runtime:
        service = runtime.conditions()
        unit = runtime.equipment().unit_by_serial(serial_number)
        readings = service.readings(
            unit.id,
            kind=None
            if kind_text is None
            else parse_enum(MeasurementKind, kind_text, field="kind"),
            limit=limit,
        )
    if as_json:
        emit_json([reading.to_json() for reading in readings], sys.stdout)
    elif readings:
        emit_table(
            ["TAKEN", "KIND", "VALUE", "LEVEL", "BY"],
            [
                [
                    reading.taken_at,
                    reading.kind.value,
                    f"{reading.value():g}",
                    level_of(reading).value,
                    reading.taken_by,
                ]
                for reading in readings
            ],
            sys.stdout,
        )
    if not readings:
        raise NoResultError("that unit has no readings", serial=serial_number)


@condition_group.command("trend")
@click.argument("serial_number")
@click.option(
    "--kind",
    "kind_text",
    required=True,
    type=click.Choice(KINDS),
    help="Which measurement to follow.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the trend as JSON.")
@click.pass_context
def trend_command(ctx: click.Context, serial_number: str, kind_text: str, as_json: bool) -> None:
    """How one measurement has moved on a unit, oldest reading first."""
    with runtime_from(ctx) as runtime:
        unit = runtime.equipment().unit_by_serial(serial_number)
        trend = runtime.conditions().trend(
            unit.id, parse_enum(MeasurementKind, kind_text, field="kind")
        )
    if as_json:
        emit_json(
            {
                "serial": trend.serial_number,
                "kind": trend.kind.value,
                "readings": [
                    {
                        "taken_at": reading.taken_at,
                        "value": reading.value(),
                        "level": level_of(reading).value,
                    }
                    for reading in trend.readings
                ],
                "change": trend.change / 1000,
                "rising": trend.rising,
            },
            sys.stdout,
        )
        return
    if not trend.readings:
        raise NoResultError("that unit has no readings of that kind", serial=serial_number)
    emit_table(
        ["TAKEN", "VALUE", "LEVEL"],
        [
            [reading.taken_at[:10], f"{reading.value():g}", level_of(reading).value]
            for reading in trend.readings
        ],
        sys.stdout,
    )
    emit_lines(
        [f"{len(trend.readings)} readings, change {trend.change / 1000:+g}"],
        sys.stdout,
    )


condition_flags.register(condition_group)


def _emit_reading(reading: ConditionReading, as_json: bool) -> None:
    if as_json:
        emit_json(reading.to_json(), sys.stdout)
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["id", reading.id],
            ["kind", reading.kind.value],
            ["value", f"{reading.value():g}"],
            ["level", level_of(reading).value],
            ["taken at", reading.taken_at],
            ["taken by", reading.taken_by],
            ["instrument", reading.tool_id or ""],
            ["work order", reading.work_order_id or ""],
            ["note", reading.note],
        ],
        sys.stdout,
    )


def _milli(text: str) -> int:
    """Read a measurement as an integer count of thousandths, refusing anything finer."""
    from decimal import Decimal, InvalidOperation

    from cogwright.specs.errors import ValidationError

    try:
        value = Decimal(text.strip())
    except (InvalidOperation, AttributeError) as invalid:
        raise ValidationError("the reading must be a decimal number", value=text) from invalid
    if value < 0:
        raise ValidationError("a reading must not be negative", value=text)
    scaled = value * 1000
    if scaled != scaled.to_integral_value():
        raise ValidationError("a reading is finer than a thousandth", value=text)
    return int(scaled)


def _day(text: str) -> str:
    from cogwright.domain.tooling import as_day

    return as_day(text)
