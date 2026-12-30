"""Glue shared by the command modules.

It lives in its own module rather than in `cli.main` because the command modules
are imported by the group they hang off: importing the group back would be a cycle.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import click

from cogwright.cli.runtime import Runtime
from cogwright.config import Settings
from cogwright.specs.errors import CogwrightError, UsageError


@contextmanager
def runtime_from(ctx: click.Context) -> Iterator[Runtime]:
    """Open the runtime for one command and always close it."""
    settings = ctx.find_object(Settings)
    if settings is None:  # pragma: no cover - the group always sets it
        raise CogwrightError("the command was invoked without its settings")
    runtime = Runtime(settings)
    try:
        yield runtime
    finally:
        runtime.close()


def settings_from(ctx: click.Context) -> Settings:
    settings = ctx.find_object(Settings)
    if settings is None:  # pragma: no cover - the group always sets it
        raise CogwrightError("the command was invoked without its settings")
    return settings


def checked_top(top: int) -> int:
    """The cap a board may apply.

    Every board sliced with `max(top, 0)`, so `--top 0` printed an empty page and
    `--top -3` did the same: a board that silently has nothing in it is worse than
    a refusal, because it reads as "no rows" rather than "you asked for none".
    """
    if top < 1:
        raise UsageError("--top must be at least 1", top=top)
    return top
