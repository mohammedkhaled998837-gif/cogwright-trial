"""`cogwright backup`: write, verify and restore the database file."""

from __future__ import annotations

import sys
from pathlib import Path

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.errors import UnhealthyError
from cogwright.store.backup import BackupReport


@click.group("backup")
def backup_group() -> None:
    """Write, verify and restore a database backup."""


@backup_group.command("create")
@click.option(
    "--to",
    "target",
    required=True,
    type=click.Path(path_type=Path),
    help="Where to write the backup file.",
)
@click.option("--force", is_flag=True, help="Replace a file that is already there.")
@click.option("--json", "as_json", is_flag=True, help="Emit the verification as JSON.")
@click.pass_context
def create_command(ctx: click.Context, target: Path, force: bool, as_json: bool) -> None:
    """Write a verified copy of the database."""
    with runtime_from(ctx) as runtime:
        report = runtime.backups().backup(target, actor=runtime.settings.actor, overwrite=force)
    _emit(report, as_json)


@backup_group.command("verify")
@click.argument("path", type=click.Path(path_type=Path, exists=False))
@click.option("--json", "as_json", is_flag=True, help="Emit the verification as JSON.")
@click.pass_context
def verify_command(ctx: click.Context, path: Path, as_json: bool) -> None:
    """Check a backup file without writing anything."""
    with runtime_from(ctx) as runtime:
        report = runtime.backups().inspect(path)
    _emit(report, as_json)


@backup_group.command("restore")
@click.option(
    "--from",
    "source",
    required=True,
    type=click.Path(path_type=Path),
    help="The backup to restore.",
)
@click.option("--force", is_flag=True, help="Replace the database that is already there.")
@click.option("--json", "as_json", is_flag=True, help="Emit the verification as JSON.")
@click.pass_context
def restore_command(ctx: click.Context, source: Path, force: bool, as_json: bool) -> None:
    """Replace the database with a verified backup."""
    with runtime_from(ctx) as runtime:
        report = runtime.backups().restore(source, actor=runtime.settings.actor, overwrite=force)
    _emit(report, as_json)


def _emit(report: BackupReport, as_json: bool) -> None:
    if as_json:
        emit_json(report.to_json(), sys.stdout)
    else:
        emit_table(
            ["FIELD", "VALUE"],
            [
                ["path", str(report.path)],
                ["bytes", str(report.byte_size)],
                ["schema version", str(report.schema_version)],
                ["audit entries", str(report.audit_entries)],
                ["integrity", "ok" if report.integrity_ok else "broken"],
                ["audit chain", "intact" if report.audit_ok else "broken"],
            ],
            sys.stdout,
        )
    if not report.ok:
        raise UnhealthyError(
            "the backup failed verification",
            path=str(report.path),
            audit_ok=report.audit_ok,
            integrity_ok=report.integrity_ok,
        )
