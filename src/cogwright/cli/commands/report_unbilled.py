"""`cogwright report unbilled`: the work done that no invoice covers yet.

The shop spends the labour and takes the parts off the shelf long before the bill is
written, and this report is the only place that says what that comes to.
"""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_types import (
    SiteUnbilled,
    StateUnbilled,
    TechnicianUnbilled,
    UnbilledWork,
)
from cogwright.specs.errors import NoResultError, UsageError


def register(group: click.Group) -> None:
    """Attach the unbilled report to the report group."""
    group.add_command(unbilled_command)


@click.command("unbilled")
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="Split the money by the site the work was done at.",
)
@click.option(
    "--by-state",
    "by_state",
    is_flag=True,
    help="Split the money by the state the job is sitting in.",
)
@click.option(
    "--by-technician",
    "by_technician",
    is_flag=True,
    help="Split the labour by the person whose hours are sitting unbilled.",
)
@click.option("--top", type=int, default=None, help="Show only the heaviest few rows.")
@click.option("--json", "as_json", is_flag=True, help="Emit the figures as JSON.")
@click.pass_context
def unbilled_command(
    ctx: click.Context,
    by_site: bool,
    by_state: bool,
    by_technician: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Work already done on jobs no invoice has been written for yet."""
    if top is not None and top < 1:
        raise UsageError("--top must be at least 1", top=top)
    if sum((by_site, by_state, by_technician)) > 1:
        raise UsageError(
            "--by-site, --by-state and --by-technician are three different boards", flags="both"
        )
    with runtime_from(ctx) as runtime:
        if by_site:
            places: list[SiteUnbilled] = runtime.reports().unbilled_by_site()
            if top is not None:
                places = places[:top]
            if not places:
                raise NoResultError("no job is holding unbilled work")
            emit_board(UNBILLED_SITE_BOARD, places, as_json=as_json)
            return
        if by_technician:
            people: list[TechnicianUnbilled] = runtime.reports().unbilled_by_technician()
            if top is not None:
                people = people[:top]
            if not people:
                raise NoResultError("no job is holding unbilled work")
            emit_board(UNBILLED_TECHNICIAN_BOARD, people, as_json=as_json)
            return
        if by_state:
            stuck: list[StateUnbilled] = runtime.reports().unbilled_by_state()
            if top is not None:
                stuck = stuck[:top]
            if not stuck:
                raise NoResultError("no job is holding unbilled work")
            emit_board(UNBILLED_STATE_BOARD, stuck, as_json=as_json)
            return
        figures: UnbilledWork = runtime.reports().unbilled()
    if as_json:
        emit_json(
            {
                "jobs": figures.jobs,
                "labour": figures.labour.render(),
                "parts": figures.parts.render(),
                "total": figures.total.render(),
            },
            sys.stdout,
        )
        return
    if figures.jobs == 0:
        raise NoResultError("no job is holding unbilled work")
    emit_table(
        ["WHAT", "AMOUNT"],
        [
            ["JOBS", str(figures.jobs)],
            ["LABOUR", figures.labour.render()],
            ["PARTS", figures.parts.render()],
            ["TOTAL", figures.total.render()],
        ],
        sys.stdout,
    )


UNBILLED_STATE_BOARD = Board(
    build=lambda row: {
        "state": row.state,
        "jobs": row.jobs,
        "labour": row.labour.render(),
        "parts": row.parts.render(),
        "total": row.total.render(),
    },
    columns=(
        ("STATE", "state"),
        ("JOBS", "jobs"),
        ("LABOUR", "labour"),
        ("PARTS", "parts"),
        ("TOTAL", "total"),
    ),
    empty="no job is holding unbilled work",
)


UNBILLED_TECHNICIAN_BOARD = Board(
    build=lambda row: {
        "technician": row.technician,
        "jobs": row.jobs,
        "labour": row.labour.render(),
    },
    columns=(("TECHNICIAN", "technician"), ("JOBS", "jobs"), ("LABOUR", "labour")),
    empty="no job is holding unbilled work",
)

UNBILLED_SITE_BOARD = Board(
    build=lambda row: {
        "site": row.site_code,
        "name": row.site_name,
        "jobs": row.jobs,
        "labour": row.labour.render(),
        "parts": row.parts.render(),
        "total": row.total.render(),
    },
    columns=(
        ("SITE", "site"),
        ("NAME", "name"),
        ("JOBS", "jobs"),
        ("LABOUR", "labour"),
        ("PARTS", "parts"),
        ("TOTAL", "total"),
    ),
    empty="no job is holding unbilled work",
)
