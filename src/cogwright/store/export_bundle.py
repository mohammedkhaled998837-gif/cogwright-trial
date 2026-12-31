"""The whole export in one directory: every entity written as its own CSV.

An accountant who wants the shop's year should not have to type forty commands, and a backup
that is missing a file looks complete until the day it is needed. So the bundle writes every
entity, names the ones that had nothing in them, and refuses to replace anything already at a
path unless the operator says `--force`.
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from pathlib import Path

from cogwright.specs.clock import Clock
from cogwright.specs.errors import StorageError
from cogwright.specs.targets import refuse_existing
from cogwright.store.database import Database
from cogwright.store.export import export_columns, export_names, export_rows


@dataclass(frozen=True)
class Bundle:
    """What a bundle wrote, and which entities it left out because there was nothing in them."""

    directory: Path
    written: tuple[str, ...]
    empty: tuple[str, ...]


def export_bundle(
    database: Database, directory: Path, *, force: bool = False, clock: Clock | None = None
) -> Bundle:
    """Write every entity into its own CSV under one directory.

    Every refusal happens before the first file is written. A bundle that stops halfway
    leaves a directory that looks like a complete backup and is not one.
    """
    planned: list[tuple[str, list[dict[str, str]]]] = []
    empty: list[str] = []
    for name in export_names():
        rows = export_rows(database, name, clock=clock)
        if not rows:
            empty.append(name)
            continue
        planned.append((name, rows))
    for name, _ in planned:
        refuse_existing(directory / f"{name}.csv", force=force)
    directory.mkdir(parents=True, exist_ok=True)
    for name, rows in planned:
        write_csv(directory / f"{name}.csv", export_columns(name), rows)
    return Bundle(
        directory=directory,
        written=tuple(name for name, _ in planned),
        empty=tuple(empty),
    )


def write_csv(target: Path, columns: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    """Write the export beside its target and swap it in with one rename.

    A CSV that stops halfway is worse than no CSV: it has a header and rows and looks
    complete, and the person who took it as a backup finds out later.
    """
    temporary = target.with_name(f".{target.name}.writing")
    try:
        with temporary.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(columns), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(target)
    except OSError as failure:
        temporary.unlink(missing_ok=True)
        raise StorageError(
            "could not write the export", path=str(target), reason=str(failure)
        ) from failure


__all__ = ["Bundle", "export_bundle", "write_csv"]
