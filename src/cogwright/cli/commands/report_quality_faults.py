"""The two quality reports: whether the repair held, and which fault keeps coming back.

They are printed here rather than in the module that registers them because both read a return
window and both answer with the same shape - a count beside the rate - so the two are easier to
keep honest side by side.
"""

from __future__ import annotations

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.main_support import runtime_from
from cogwright.domain.report_types import (
    DefectRepeat,
    ModelRepeat,
    SiteRework,
    TechnicianRework,
    UnitRepeat,
)
from cogwright.specs.errors import NoResultError, UsageError

#: The longest return window a quality report will read, in days.
MAX_WITHIN_DAYS = 3650


@click.command("rework")
@click.option(
    "--days", type=int, default=90, show_default=True, help="How far back to count releases."
)
@click.option(
    "--within",
    "within_days",
    type=int,
    default=30,
    show_default=True,
    help="How soon the unit must come back for the job to count as rework.",
)
@click.option(
    "--min-releases",
    "min_releases",
    type=int,
    default=1,
    show_default=True,
    help="Leave out technicians with fewer releases than this.",
)
@click.option(
    "--by-site",
    "by_site",
    is_flag=True,
    help="Rank the sites the machines keep coming back from instead of the technicians.",
)
@click.option("--top", type=int, default=None, help="Show only the worst few rows.")
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def rework_command(
    ctx: click.Context,
    days: int,
    within_days: int,
    min_releases: int,
    by_site: bool,
    top: int | None,
    as_json: bool,
) -> None:
    """Releases per technician and how many units came back inside the window."""
    if days < 1:
        raise UsageError("--days must be at least 1", days=days)
    if within_days < 1:
        raise UsageError("--within must be at least 1", within=within_days)
    if within_days > MAX_WITHIN_DAYS:
        raise UsageError(
            "--within is longer than a shop history; that window is the whole record",
            within=within_days,
            limit=MAX_WITHIN_DAYS,
        )
    if min_releases < 1:
        raise UsageError("--min-releases must be at least 1", min_releases=min_releases)
    if by_site:
        with runtime_from(ctx) as runtime:
            places: list[SiteRework] = runtime.reports().rework_by_site(
                days=days, within_days=within_days, min_releases=min_releases
            )
        if top is not None:
            if top < 1:
                raise UsageError("--top must be at least 1", top=top)
            places = places[:top]
        if not places:
            raise NoResultError("no job has been released in that window")
        emit_board(REWORK_SITE_BOARD, places, as_json=as_json)
        return
    with runtime_from(ctx) as runtime:
        rows: list[TechnicianRework] = runtime.reports().rework(
            days=days, within_days=within_days, min_releases=min_releases
        )
    if top is not None:
        if top < 1:
            raise UsageError("--top must be at least 1", top=top)
        rows = rows[:top]
    if not rows:
        raise NoResultError("no job has been released in that window")
    emit_board(REWORK_BOARD, rows, as_json=as_json)


@click.command("repeat-faults")
@click.option(
    "--days", type=int, default=365, show_default=True, help="How far back to read findings."
)
@click.option(
    "--within",
    "within_days",
    type=int,
    default=90,
    show_default=True,
    help="How soon the same code must come back to count as a repeat.",
)
@click.option(
    "--by-unit",
    "by_unit",
    is_flag=True,
    help="Rank the units the faults keep coming back to instead of the codes.",
)
@click.option(
    "--by-model",
    "by_model",
    is_flag=True,
    help="Rank the machine models the faults keep coming back to instead of the codes.",
)
@click.option(
    "--min-findings",
    "min_findings",
    type=int,
    default=1,
    show_default=True,
    help="Leave out codes seen fewer times than this.",
)
@click.option("--top", type=int, default=None, help="Show only the worst few codes.")
@click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
@click.pass_context
def repeat_faults_command(
    ctx: click.Context,
    days: int,
    within_days: int,
    by_unit: bool,
    by_model: bool,
    min_findings: int,
    top: int | None,
    as_json: bool,
) -> None:
    """Which faults came back on the same unit, and how often, by fault code."""
    if days < 1:
        raise UsageError("--days must be at least 1", days=days)
    if within_days < 1:
        raise UsageError("--within must be at least 1", within=within_days)
    if within_days > MAX_WITHIN_DAYS:
        raise UsageError(
            "--within is longer than a shop history; that window is the whole record",
            within=within_days,
            limit=MAX_WITHIN_DAYS,
        )
    if min_findings < 1:
        raise UsageError("--min-findings must be at least 1", min_findings=min_findings)
    if by_unit and by_model:
        raise UsageError("pick one board: --by-unit or --by-model")
    with runtime_from(ctx) as runtime:
        if by_model:
            models: list[ModelRepeat] = runtime.reports().repeat_faults_by_model(
                days=days, within_days=within_days, min_findings=min_findings
            )
            if top is not None:
                if top < 1:
                    raise UsageError("--top must be at least 1", top=top)
                models = models[:top]
            if not models:
                raise NoResultError("no fault has been recorded in that window")
            emit_board(MODEL_REPEAT_BOARD, models, as_json=as_json)
            return
        if by_unit:
            units: list[UnitRepeat] = runtime.reports().repeat_faults_by_unit(
                days=days, within_days=within_days, min_findings=min_findings
            )
            if top is not None:
                if top < 1:
                    raise UsageError("--top must be at least 1", top=top)
                units = units[:top]
            if not units:
                raise NoResultError("no fault has been recorded in that window")
            emit_board(UNIT_REPEAT_BOARD, units, as_json=as_json)
            return
        rows: list[DefectRepeat] = runtime.reports().repeat_faults(
            days=days, within_days=within_days, min_findings=min_findings
        )
    if top is not None:
        if top < 1:
            raise UsageError("--top must be at least 1", top=top)
        rows = rows[:top]
    if not rows:
        raise NoResultError("no fault has been recorded in that window")
    emit_board(REPEAT_FAULTS_BOARD, rows, as_json=as_json)


REWORK_BOARD = Board(
    build=lambda row: {
        "technician": row.technician,
        "releases": row.releases,
        "reworks": row.reworks,
        "rate": f"{row.rate:.1f}%",
        "days": row.average_days_to_return,
    },
    columns=(
        ("TECHNICIAN", "technician"),
        ("RELEASES", "releases"),
        ("CAME BACK", "reworks"),
        ("RATE", "rate"),
        ("DAYS BACK", "days"),
    ),
    empty="no job has been released in that window",
)

REWORK_SITE_BOARD = Board(
    build=lambda row: {
        "site": row.site_code,
        "name": row.site_name,
        "releases": row.releases,
        "reworks": row.reworks,
        "rate": f"{row.rate:.1f}%",
        "days": row.average_days_to_return,
    },
    columns=(
        ("SITE", "site"),
        ("NAME", "name"),
        ("RELEASES", "releases"),
        ("CAME BACK", "reworks"),
        ("RATE", "rate"),
        ("DAYS BACK", "days"),
    ),
    empty="no job has been released in that window",
)

MODEL_REPEAT_BOARD = Board(
    build=lambda row: {
        "maker": row.manufacturer,
        "model": row.model_code,
        "findings": row.findings,
        "repeats": row.repeats,
        "rate": f"{row.rate:.1f}%",
    },
    columns=(
        ("MAKER", "maker"),
        ("MODEL", "model"),
        ("FINDINGS", "findings"),
        ("CAME BACK", "repeats"),
        ("RATE", "rate"),
    ),
    empty="no fault has been recorded in that window",
)

REPEAT_FAULTS_BOARD = Board(
    build=lambda row: {
        "defect": row.defect_code,
        "findings": row.findings,
        "repeats": row.repeats,
        "rate": f"{row.rate:.1f}%",
    },
    columns=(
        ("DEFECT", "defect"),
        ("FINDINGS", "findings"),
        ("CAME BACK", "repeats"),
        ("RATE", "rate"),
    ),
    empty="no fault has been recorded in that window",
)


UNIT_REPEAT_BOARD = Board(
    build=lambda row: {
        "serial": row.serial_number,
        "findings": row.findings,
        "repeats": row.repeats,
        "rate": f"{row.rate:.1f}%",
    },
    columns=(
        ("SERIAL", "serial"),
        ("FINDINGS", "findings"),
        ("CAME BACK", "repeats"),
        ("RATE", "rate"),
    ),
    empty="no fault has been recorded in that window",
)
