"""The state graph on the command line: move a job, hold it, resume it."""

from __future__ import annotations

from collections.abc import Callable

import click

from cogwright.cli.main_support import runtime_from
from cogwright.specs.enums import WorkOrderState, parse_enum
from cogwright.specs.records.work import WorkOrder


def register(
    group: click.Group, *, states: list[str], emit_order: Callable[[WorkOrder, bool], None]
) -> None:
    """Attach the transition commands, borrowing the group's own helpers.

    The helpers are passed in rather than imported, so neither module has to import the
    other and the registration stays a plain call.
    """

    @group.command("move")
    @click.argument("number")
    @click.option(
        "--to", "target_text", required=True, type=click.Choice(states), help="Target state."
    )
    @click.option("--reason", default="", help="Required when resuming work after a void.")
    @click.option("--json", "as_json", is_flag=True, help="Emit the updated job as JSON.")
    @click.pass_context
    def move_command(
        ctx: click.Context, number: str, target_text: str, reason: str, as_json: bool
    ) -> None:
        """Move a job to another state."""
        with runtime_from(ctx) as runtime:
            service = runtime.work_orders()
            order = service.by_number(number)
            updated = service.transition(
                order.id,
                actor=runtime.settings.actor,
                reason=reason,
                target=parse_enum(WorkOrderState, target_text, field="to"),
            )
        emit_order(updated, as_json)

    @group.command("hold")
    @click.argument("number")
    @click.option("--reason", required=True, help="Why the job is parked.")
    @click.option("--json", "as_json", is_flag=True, help="Emit the updated job as JSON.")
    @click.pass_context
    def hold_command(ctx: click.Context, number: str, reason: str, as_json: bool) -> None:
        """Park a job, remembering where it will resume."""
        with runtime_from(ctx) as runtime:
            service = runtime.work_orders()
            order = service.by_number(number)
            updated = service.hold(order.id, actor=runtime.settings.actor, reason=reason)
        emit_order(updated, as_json)

    @group.command("resume")
    @click.argument("number")
    @click.option("--json", "as_json", is_flag=True, help="Emit the updated job as JSON.")
    @click.pass_context
    def resume_command(ctx: click.Context, number: str, as_json: bool) -> None:
        """Resume a job that was on hold."""
        with runtime_from(ctx) as runtime:
            service = runtime.work_orders()
            order = service.by_number(number)
            updated = service.resume(order.id, actor=runtime.settings.actor)
        emit_order(updated, as_json)
