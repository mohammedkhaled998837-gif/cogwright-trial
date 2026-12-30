"""A machine's own file: the jobs it has had and what it has run.

The history borrows the equipment group's lookup and rendering helpers rather than
importing the module that defines them, so neither file imports the other.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_lines, emit_table


def register(group: click.Group) -> None:
    """Attach the history command to the equipment group."""

    @group.command("history")
    @click.argument("serial_number")
    @click.option("--limit", default=50, show_default=True, help="Maximum jobs to return.")
    @click.option("--json", "as_json", is_flag=True, help="Emit the history as JSON.")
    @click.pass_context
    def history_command(ctx: click.Context, serial_number: str, limit: int, as_json: bool) -> None:
        """Every job opened on one machine, newest first."""
        with runtime_from(ctx) as runtime:
            unit = runtime.equipment().unit_by_serial(serial_number)
            orders = runtime.work_orders().for_unit(unit.id, limit=limit)
            readings = runtime.conditions().latest(unit.id)
        if as_json:
            emit_json(
                {
                    "serial": unit.serial_number,
                    "running": unit.running.to_json(),
                    "jobs": [order.to_json() for order in orders],
                    "readings": [reading.to_json() for reading in readings],
                },
                sys.stdout,
            )
        else:
            emit_table(
                ["NUMBER", "STATE", "OPENED", "CLOSED"],
                [
                    [
                        order.number,
                        order.state.value,
                        order.opened_at[:10],
                        (order.closed_at or "")[:10],
                    ]
                    for order in orders
                ],
                sys.stdout,
            )
            emit_lines(
                [
                    f"{unit.serial_number} has run {unit.running.render()} hours, "
                    f"with {len(orders)} jobs and {len(readings)} kinds of reading on record"
                ],
                sys.stdout,
            )
