"""`cogwright export`: the tables as CSV, for a spreadsheet.

Written beside the target and swapped in with one rename, so a failure halfway leaves no
file that looks like a complete export.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_lines
from cogwright.cli.targets import refuse_existing
from cogwright.specs.errors import NoResultError, UsageError, ValidationError
from cogwright.store.export import (
    WINDOW_COLUMNS,
    export_columns,
    export_names,
    export_rows,
)
from cogwright.store.export_bundle import export_bundle, write_csv

ENTITIES = export_names()


@click.group("export")
def export_group() -> None:
    """Write an entity to CSV."""


def _export_command(name: str) -> click.Command:
    @click.command(name)
    @click.option(
        "--to",
        "target",
        default=None,
        type=click.Path(path_type=Path),
        help="File to write. Defaults to standard output.",
    )
    @click.option(
        "--force",
        "force",
        is_flag=True,
        help="Replace the file if one is already at that path.",
    )
    @click.option("--since", "since", default=None, help="Only rows from this date on.")
    @click.option("--until", "until", default=None, help="Only rows before this date.")
    @click.pass_context
    def command(
        ctx: click.Context,
        target: Path | None,
        force: bool,
        since: str | None,
        until: str | None,
    ) -> None:
        """Write the entity to a CSV file or to standard output."""
        if (since is not None or until is not None) and name not in WINDOW_COLUMNS:
            raise ValidationError("that entity has no date of its own to window on", entity=name)
        with runtime_from(ctx) as runtime:
            rows = export_rows(
                runtime.database, name, clock=runtime.clock, since=since, until=until
            )
        if not rows:
            raise NoResultError(_empty_message(name))
        columns = export_columns(name)
        if target is not None:
            refuse_existing(target, force=force)
        if target is None:
            writer = csv.DictWriter(sys.stdout, fieldnames=list(columns), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            return
        write_csv(target, columns, rows)
        emit_lines([f"wrote {len(rows)} {name} rows to {target}"], sys.stdout)

    return command


#: The entities named in the singular, so the refusal reads as English. "There are no stock
#: to export" is the kind of sentence that makes a tool feel unfinished.
MASS_NOUNS = frozenset({"stock"})


def _empty_message(name: str) -> str:
    """What to say when there is nothing to write, in the number the entity is said in."""
    if name in MASS_NOUNS:
        return f"there is no {name} to export"
    return f"there are no {name} to export"


for _entity in ENTITIES:
    export_group.add_command(_export_command(_entity))


@export_group.command("all")
@click.option(
    "--to",
    "directory",
    required=True,
    type=click.Path(path_type=Path),
    help="Directory to write every entity into, one CSV per entity.",
)
@click.option(
    "--force",
    "force",
    is_flag=True,
    help="Replace the files already in that directory.",
)
@click.pass_context
def all_command(ctx: click.Context, directory: Path, force: bool) -> None:
    """Write every entity into its own CSV under one directory."""
    if directory.exists() and not directory.is_dir():
        raise UsageError("--to must be a directory", path=str(directory))
    with runtime_from(ctx) as runtime:
        bundle = export_bundle(runtime.database, directory, force=force, clock=runtime.clock)
    if not bundle.written:
        raise NoResultError("there is nothing to export yet")
    lines = [f"wrote {len(bundle.written)} entities to {bundle.directory}"]
    if bundle.empty:
        left_out = ", ".join(bundle.empty)
        lines.append(f"left out {len(bundle.empty)} with nothing in them: {left_out}")
    emit_lines(lines, sys.stdout)
