"""`cogwright work-order`: open a job, record findings, move it along."""

from __future__ import annotations

import sys

import click

from cogwright.cli.commands import workorder_evidence, workorder_flow
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.condition import level_of
from cogwright.specs.enums import (
    DefectCode,
    Priority,
    Severity,
    WorkOrderState,
    parse_enum,
)
from cogwright.specs.errors import NoResultError
from cogwright.specs.records.work import WorkOrder

STATES = [member.value for member in WorkOrderState]
PRIORITIES = [member.value for member in Priority]
SEVERITIES = [member.value for member in Severity]
DEFECTS = [member.value for member in DefectCode]


@click.group("work-order")
def work_order_group() -> None:
    """Open and drive repair jobs."""


@work_order_group.command("open")
@click.option("--unit", "serial_number", required=True, help="Serial number taken in.")
@click.option("--fault", default="", help="What the customer reported.")
@click.option(
    "--priority",
    "priority_text",
    default="normal",
    show_default=True,
    type=click.Choice(PRIORITIES),
    help="How urgent the job is.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the created job as JSON.")
@click.pass_context
def open_command(
    ctx: click.Context,
    serial_number: str,
    fault: str,
    priority_text: str,
    as_json: bool,
) -> None:
    """Take a unit into the shop and open a job for it."""
    with runtime_from(ctx) as runtime:
        equipment = runtime.equipment()
        unit = equipment.unit_by_serial(serial_number)
        order = runtime.work_orders().open(
            actor=runtime.settings.actor,
            unit_id=unit.id,
            reported_fault=fault,
            priority=parse_enum(Priority, priority_text, field="priority"),
        )
    _emit_order(order, as_json)


@work_order_group.command("diagnose")
@click.argument("number")
@click.option("--json", "as_json", is_flag=True, help="Emit the updated job as JSON.")
@click.pass_context
def diagnose_command(ctx: click.Context, number: str, as_json: bool) -> None:
    """Close the diagnosis stage of a job."""
    with runtime_from(ctx) as runtime:
        service = runtime.work_orders()
        order = service.by_number(number)
        updated = service.diagnose(order.id, actor=runtime.settings.actor)
    _emit_order(updated, as_json)


@work_order_group.command("show")
@click.argument("number")
@click.option("--json", "as_json", is_flag=True, help="Emit the job as JSON.")
@click.pass_context
def show_command(ctx: click.Context, number: str, as_json: bool) -> None:
    """Show one job by its number."""
    with runtime_from(ctx) as runtime:
        order = runtime.work_orders().by_number(number)
    _emit_order(order, as_json)


@work_order_group.command("readings")
@click.argument("number")
@click.option("--json", "as_json", is_flag=True, help="Emit the readings as JSON.")
@click.pass_context
def readings_command(ctx: click.Context, number: str, as_json: bool) -> None:
    """The condition readings taken under one job."""
    with runtime_from(ctx) as runtime:
        order = runtime.work_orders().by_number(number)
        readings = runtime.conditions().for_work_order(order.id)
    if as_json:
        emit_json([reading.to_json() for reading in readings], sys.stdout)
    elif readings:
        emit_table(
            ["TAKEN", "KIND", "VALUE", "LEVEL", "INSTRUMENT"],
            [
                [
                    reading.taken_at[:10],
                    reading.kind.value,
                    f"{reading.value():g}",
                    level_of(reading).value,
                    reading.tool_id or "",
                ]
                for reading in readings
            ],
            sys.stdout,
        )
    if not readings:
        raise NoResultError("no readings were taken under that job", number=number)


@work_order_group.command("history")
@click.argument("number")
@click.option("--limit", default=50, show_default=True, help="Maximum entries to return.")
@click.option("--json", "as_json", is_flag=True, help="Emit the entries as JSON.")
@click.pass_context
def history_command(ctx: click.Context, number: str, limit: int, as_json: bool) -> None:
    """What happened to one job, newest first, from the audit trail."""
    with runtime_from(ctx) as runtime:
        order = runtime.work_orders().by_number(number)
        entries = runtime.audit.history(entity="work_order", entity_id=order.id, limit=limit)
    if as_json:
        emit_json(
            [
                {
                    "id": entry.id,
                    "at": entry.at,
                    "actor": entry.actor,
                    "action": entry.action,
                    "payload": entry.payload,
                }
                for entry in entries
            ],
            sys.stdout,
        )
    elif entries:
        emit_table(
            ["WHEN", "ACTOR", "ACTION", "DETAIL"],
            [
                [
                    entry.at,
                    entry.actor,
                    entry.action,
                    ", ".join(f"{key}={value}" for key, value in sorted(entry.payload.items())),
                ]
                for entry in entries
            ],
            sys.stdout,
        )
    if not entries:
        raise NoResultError("that job has no recorded history", number=number)


@work_order_group.command("list")
@click.option(
    "--state",
    "state_text",
    default=None,
    type=click.Choice(STATES),
    help="Only jobs in this state.",
)
@click.option("--customer", "customer_code", default=None, help="Only jobs for this customer.")
@click.option("--limit", default=100, show_default=True, help="Maximum rows to return.")
@click.option("--offset", default=0, show_default=True, help="Rows to skip.")
@click.option("--json", "as_json", is_flag=True, help="Emit the listing as JSON.")
@click.pass_context
def list_command(
    ctx: click.Context,
    state_text: str | None,
    customer_code: str | None,
    limit: int,
    offset: int,
    as_json: bool,
) -> None:
    """List jobs, newest first."""
    with runtime_from(ctx) as runtime:
        customer_id = None
        if customer_code is not None:
            customer_id = runtime.customers().by_code(customer_code).id
        orders = runtime.work_orders().list(
            state=None
            if state_text is None
            else parse_enum(WorkOrderState, state_text, field="state"),
            customer_id=customer_id,
            limit=limit,
            offset=offset,
        )
    if as_json:
        emit_json([order.to_json() for order in orders], sys.stdout)
    elif orders:
        emit_table(
            ["NUMBER", "STATE", "PRIORITY", "WARRANTY", "OPENED"],
            [
                [o.number, o.state.value, o.priority.value, o.warranty_outcome.value, o.opened_at]
                for o in orders
            ],
            sys.stdout,
        )
    if not orders:
        raise NoResultError("no work orders match", state=state_text, customer=customer_code)


def _emit_order(order: WorkOrder, as_json: bool) -> None:
    if as_json:
        emit_json(order.to_json(), sys.stdout)
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["number", order.number],
            ["state", order.state.value],
            ["priority", order.priority.value],
            ["warranty", order.warranty_outcome.value],
            ["customer", order.customer_id],
            ["site", order.site_id],
            ["unit", order.unit_id],
            ["fault", order.reported_fault],
            ["opened", order.opened_at],
            ["held from", "" if order.held_from_state is None else order.held_from_state.value],
            ["closed", order.closed_at or ""],
        ],
        sys.stdout,
    )


workorder_flow.register(work_order_group, states=STATES, emit_order=_emit_order)
workorder_evidence.register(work_order_group)
