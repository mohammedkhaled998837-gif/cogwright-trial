"""Where a command may write: one check every writing command goes through.

A command that writes a file is asked to write it at a path an operator typed. If something is
already there, replacing it silently loses whatever it was - a backup taken last month, a
spreadsheet somebody filled in - and no exit code tells anyone it happened. So a write to an
existing file is refused unless the operator says `--force`, and the refusal names the file.
"""

from __future__ import annotations

from pathlib import Path

from cogwright.specs.errors import UsageError


def refuse_existing(target: Path, *, force: bool) -> None:
    """Stop a write that would replace a file already at that path."""
    if force or not target.exists():
        return
    raise UsageError(
        f"{target} already exists; pass --force to replace it",
        path=str(target),
        hint="--force",
    )


__all__ = ["refuse_existing"]
