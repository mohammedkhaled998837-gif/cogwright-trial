"""`cogwright import`: CSV rows into the database, all of them or none."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_lines
from cogwright.specs.errors import UsageError


def _rows_from(source: Path) -> list[dict[str, str]]:
    """Rows from a CSV file, with a file that cannot be read answered as a usage error.

    An operator with a spreadsheet saved in the wrong encoding, or a row with a stray comma,
    is a mistake to explain - not a crash with a reference number. Each refusal names the
    file and, where it can, the row.
    """
    try:
        with source.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise UsageError("the file has no header row", path=str(source))
            rows = [dict(row) for row in reader]
    except UnicodeDecodeError as failure:
        raise UsageError(
            "the file is not UTF-8; save it as UTF-8 and try again", path=str(source)
        ) from failure
    except csv.Error as failure:
        raise UsageError(
            "the file is not a readable CSV", path=str(source), reason=str(failure)
        ) from failure
    for position, row in enumerate(rows, start=1):
        if None in row:
            raise UsageError(
                "a row has more values than the header has columns",
                path=str(source),
                row=position,
            )
    return rows


@click.group("import")
def import_group() -> None:
    """Read a CSV into the database."""


@import_group.command("parts")
@click.option(
    "--from",
    "source",
    required=True,
    type=click.Path(path_type=Path, exists=True),
    help="CSV file holding the price list.",
)
@click.option("--currency", default=None, help="Currency of the amounts. Defaults to the setting.")
@click.option("--json", "as_json", is_flag=True, help="Emit the import report as JSON.")
@click.pass_context
def import_parts_command(
    ctx: click.Context, source: Path, currency: str | None, as_json: bool
) -> None:
    """Import a parts price list. Either every row lands or nothing does."""
    rows = _rows_from(source)
    with runtime_from(ctx) as runtime:
        result = runtime.data_io().import_parts(
            actor=runtime.settings.actor,
            rows=rows,
            currency=currency or runtime.settings.currency,
        )
    if as_json:
        emit_json(result.to_json(), sys.stdout)
        return
    emit_lines([f"imported {result.imported} parts"], sys.stdout)


@import_group.command("customers")
@click.option(
    "--from",
    "source",
    required=True,
    type=click.Path(path_type=Path, exists=True),
    help="CSV file holding the customer list.",
)
@click.option("--currency", default=None, help="Currency for rows that do not name one.")
@click.option("--json", "as_json", is_flag=True, help="Emit the import report as JSON.")
@click.pass_context
def import_customers_command(
    ctx: click.Context, source: Path, currency: str | None, as_json: bool
) -> None:
    """Import a customer list. Either every row lands or nothing does."""
    rows = _rows_from(source)
    with runtime_from(ctx) as runtime:
        result = runtime.customer_import().import_customers(
            actor=runtime.settings.actor,
            rows=rows,
            currency=currency or runtime.settings.currency,
        )
    if as_json:
        emit_json(result.to_json(), sys.stdout)
        return
    emit_lines([f"imported {result.imported} customers"], sys.stdout)


@import_group.command("sites")
@click.option(
    "--from",
    "source",
    required=True,
    type=click.Path(path_type=Path, exists=True),
    help="CSV file holding the site list.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the import report as JSON.")
@click.pass_context
def import_sites_command(ctx: click.Context, source: Path, as_json: bool) -> None:
    """Import a site list. Either every row lands or nothing does."""
    rows = _rows_from(source)
    with runtime_from(ctx) as runtime:
        result = runtime.site_import().import_sites(actor=runtime.settings.actor, rows=rows)
    if as_json:
        emit_json(result.to_json(), sys.stdout)
        return
    emit_lines([f"imported {result.imported} sites"], sys.stdout)


@import_group.command("units")
@click.option(
    "--from",
    "source",
    required=True,
    type=click.Path(path_type=Path, exists=True),
    help="CSV file holding the unit register.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the import report as JSON.")
@click.pass_context
def import_units_command(ctx: click.Context, source: Path, as_json: bool) -> None:
    """Import a unit register. Either every row lands or nothing does."""
    rows = _rows_from(source)
    with runtime_from(ctx) as runtime:
        result = runtime.unit_import().import_units(actor=runtime.settings.actor, rows=rows)
    if as_json:
        emit_json(result.to_json(), sys.stdout)
        return
    emit_lines([f"imported {result.imported} units"], sys.stdout)


@import_group.command("work-orders")
@click.option(
    "--from",
    "source",
    required=True,
    type=click.Path(path_type=Path, exists=True),
    help="CSV file holding the machines that came in.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the import report as JSON.")
@click.pass_context
def import_work_orders_command(ctx: click.Context, source: Path, as_json: bool) -> None:
    """Open a batch of jobs. Either every job opens or none does."""
    rows = _rows_from(source)
    with runtime_from(ctx) as runtime:
        result = runtime.work_order_import().import_work_orders(
            actor=runtime.settings.actor, rows=rows
        )
    if as_json:
        emit_json(result.to_json(), sys.stdout)
        return
    emit_lines([f"opened {result.imported} work orders"], sys.stdout)


@import_group.command("condition-readings")
@click.option(
    "--from",
    "source",
    required=True,
    type=click.Path(path_type=Path, exists=True),
    help="CSV file holding the readings.",
)
@click.option("--json", "as_json", is_flag=True, help="Emit the import report as JSON.")
@click.pass_context
def import_readings_command(ctx: click.Context, source: Path, as_json: bool) -> None:
    """Import condition readings. Either every row lands or nothing does."""
    rows = _rows_from(source)
    with runtime_from(ctx) as runtime:
        result = runtime.reading_import().import_readings(actor=runtime.settings.actor, rows=rows)
    if as_json:
        emit_json(result.to_json(), sys.stdout)
        return
    emit_lines([f"imported {result.imported} condition readings"], sys.stdout)
