"""`cogwright tool`: the instrument register and its calibration."""

from __future__ import annotations

import sys
from typing import cast

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.clock import from_iso
from cogwright.specs.enums import ToolKind, parse_enum
from cogwright.specs.errors import NoResultError
from cogwright.specs.records.tooling import Tool

KINDS = [member.value for member in ToolKind]


@click.group("tool")
def tool_group() -> None:
    """Register measuring instruments and keep their calibration current."""


@tool_group.command("register")
@click.option("--serial", required=True, help="Serial number stamped on the instrument.")
@click.option("--name", required=True, help="What the instrument is.")
@click.option(
    "--kind",
    "kind_text",
    required=True,
    type=click.Choice(KINDS),
    help="Which kind of instrument it is.",
)
@click.option(
    "--calibration-months", required=True, type=int, help="How long a calibration stays valid."
)
@click.option("--json", "as_json", is_flag=True, help="Emit the registered tool as JSON.")
@click.pass_context
def register_command(
    ctx: click.Context,
    serial: str,
    name: str,
    kind_text: str,
    calibration_months: int,
    as_json: bool,
) -> None:
    """Register an instrument."""
    with runtime_from(ctx) as runtime:
        tool = runtime.tools().register(
            actor=runtime.settings.actor,
            serial=serial,
            name=name,
            kind=parse_enum(ToolKind, kind_text, field="kind"),
            calibration_months=calibration_months,
        )
    _emit_tool(tool, as_json)


@tool_group.command("history")
@click.argument("serial")
@click.option("--limit", default=50, show_default=True, help="Maximum calibrations to return.")
@click.option("--json", "as_json", is_flag=True, help="Emit the history as JSON.")
@click.pass_context
def history_command(ctx: click.Context, serial: str, limit: int, as_json: bool) -> None:
    """Every calibration recorded for one instrument, newest first."""
    with runtime_from(ctx) as runtime:
        entries = runtime.tools().calibration_history(serial, limit=limit)
    if as_json:
        emit_json(
            [
                {
                    "at": entry.at,
                    "calibrated_on": entry.calibrated_on,
                    "due_on": entry.due_on,
                    "actor": entry.actor,
                }
                for entry in entries
            ],
            sys.stdout,
        )
        return
    if not entries:
        raise NoResultError("that instrument has no calibration on record")
    emit_table(
        ["CALIBRATED", "VALID UNTIL", "SIGNED BY"],
        [
            [
                entry.calibrated_on[:10],
                "" if entry.due_on is None else entry.due_on[:10],
                entry.actor,
            ]
            for entry in entries
        ],
        sys.stdout,
    )


@tool_group.command("calibrate")
@click.argument("serial")
@click.option("--on", "calibrated_on", required=True, help="The day it was calibrated.")
@click.option("--json", "as_json", is_flag=True, help="Emit the updated tool as JSON.")
@click.pass_context
def calibrate_command(ctx: click.Context, serial: str, calibrated_on: str, as_json: bool) -> None:
    """Record a calibration."""
    with runtime_from(ctx) as runtime:
        tool = runtime.tools().calibrate(
            serial, actor=runtime.settings.actor, calibrated_on=calibrated_on
        )
    _emit_tool(tool, as_json)


@tool_group.command("retire")
@click.argument("serial")
@click.option("--json", "as_json", is_flag=True, help="Emit the retired tool as JSON.")
@click.pass_context
def retire_command(ctx: click.Context, serial: str, as_json: bool) -> None:
    """Retire an instrument from service."""
    with runtime_from(ctx) as runtime:
        tool = runtime.tools().retire(serial, actor=runtime.settings.actor)
    _emit_tool(tool, as_json)


@tool_group.command("list")
@click.option(
    "--kind",
    "kind_text",
    default=None,
    type=click.Choice(KINDS),
    help="Only instruments of this kind.",
)
@click.option("--all", "include_retired", is_flag=True, help="Include retired instruments.")
@click.option("--json", "as_json", is_flag=True, help="Emit the register as JSON.")
@click.pass_context
def list_command(
    ctx: click.Context, kind_text: str | None, include_retired: bool, as_json: bool
) -> None:
    """List the instrument register."""
    with runtime_from(ctx) as runtime:
        tools = runtime.tools().tools(
            kind=None if kind_text is None else parse_enum(ToolKind, kind_text, field="kind"),
            include_retired=include_retired,
        )
    if as_json:
        emit_json([tool.to_json() for tool in tools], sys.stdout)
    elif tools:
        emit_table(
            ["SERIAL", "NAME", "KIND", "CALIBRATED", "DUE", "RETIRED"],
            [
                [
                    t.serial,
                    t.name,
                    t.kind.value,
                    t.calibrated_on or "",
                    t.calibration_due_on or "",
                    "yes" if t.retired else "",
                ]
                for t in tools
            ],
            sys.stdout,
        )
    if not tools:
        raise NoResultError("the instrument register is empty", kind=kind_text)


@tool_group.command("due")
@click.option(
    "--within-days",
    default=30,
    show_default=True,
    help="How far ahead to look for a lapsed calibration.",
)
@click.option(
    "--by-kind",
    "by_kind",
    is_flag=True,
    help="One line per kind of instrument instead of one line per instrument.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the instruments as JSON.")
@click.pass_context
def due_command(ctx: click.Context, within_days: int, by_kind: bool, as_json: bool) -> None:
    """Instruments whose calibration lapses inside the window."""
    with runtime_from(ctx) as runtime:
        service = runtime.tools()
        if by_kind:
            rows = service.due_by_kind(within_days=within_days)
            _emit_due_kinds(rows, as_json)
            return
        tools = service.due_for_calibration(within_days=within_days)
        today = runtime.clock.now()
    if as_json:
        emit_json([tool.to_json() for tool in tools], sys.stdout)
    elif tools:
        emit_table(
            ["SERIAL", "NAME", "KIND", "DUE", "DAYS LEFT"],
            [
                [
                    tool.serial,
                    tool.name,
                    tool.kind.value,
                    tool.calibration_due_on or "",
                    str((from_iso(tool.calibration_due_on or "") - today).days),
                ]
                for tool in tools
            ],
            sys.stdout,
        )
    if not tools:
        raise NoResultError("no calibration lapses in that window", within_days=within_days)


def _emit_due_kinds(rows: list[dict[str, object]], as_json: bool) -> None:
    """One line per kind of instrument, soonest lapse first, with the serials behind the count."""
    if as_json:
        emit_json(rows, sys.stdout)
        return
    if not rows:
        raise NoResultError("no calibration lapses in that window")
    emit_table(
        ["KIND", "INSTRUMENTS", "SOONEST", "SERIALS"],
        [
            [
                str(row["kind"]),
                str(row["tools"]),
                str(row["soonest_due_on"]),
                ", ".join(str(serial) for serial in cast("list[str]", row["serials"])),
            ]
            for row in rows
        ],
        sys.stdout,
    )


@tool_group.command("uses")
@click.argument("number")
@click.option("--json", "as_json", is_flag=True, help="Emit the uses as JSON.")
@click.pass_context
def uses_command(ctx: click.Context, number: str, as_json: bool) -> None:
    """Show which instruments were used on a job, and whether they were in calibration."""
    with runtime_from(ctx) as runtime:
        service = runtime.tools()
        order = runtime.work_orders().by_number(number)
        detailed = service.uses_with_serials(order.id)
        lapsed = service.uncalibrated_uses(order.id)
    if as_json:
        emit_json({"uses": detailed, "out_of_calibration": lapsed}, sys.stdout)
        return
    if detailed:
        emit_table(
            ["TOOL", "USED ON", "RECORDED BY", "IN CALIBRATION"],
            [
                [
                    str(row["serial"]),
                    str(row["used_on"]),
                    str(row["recorded_by"]),
                    "yes" if row["in_calibration"] else "no",
                ]
                for row in detailed
            ],
            sys.stdout,
        )
        return
    raise NoResultError("no instrument was recorded against that job", number=number)


def _emit_tool(tool: Tool, as_json: bool) -> None:
    if as_json:
        emit_json(tool.to_json(), sys.stdout)
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["id", tool.id],
            ["serial", tool.serial],
            ["name", tool.name],
            ["kind", tool.kind.value],
            ["calibration months", str(tool.calibration_months)],
            ["calibrated on", tool.calibrated_on or ""],
            ["due on", tool.calibration_due_on or ""],
            ["retired", "yes" if tool.retired else "no"],
        ],
        sys.stdout,
    )
