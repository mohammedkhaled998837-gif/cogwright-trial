"""Process metrics, in the Prometheus text format.

A CLI is not a web service, but a shop runs it from a scheduler and a container, and
"how often does this command fail, and how long does it take" is a question the
operator should not have to answer by grepping logs.
"""

from __future__ import annotations

import sys

import click
from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest

from cogwright.specs.clock import SystemClock, to_iso
from cogwright.store.database import Database

#: One registry for the process, so the HTTP surface and the tests read the same state.
REGISTRY = CollectorRegistry()

COMMANDS = Counter(
    "cogwright_commands_total",
    "Commands run, by command and how they ended.",
    ["command", "status"],
    registry=REGISTRY,
)

DURATION = Histogram(
    "cogwright_command_seconds",
    "Wall time a command took, by command.",
    ["command"],
    registry=REGISTRY,
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)


def _option_named(command: click.Command, token: str) -> click.Option | None:
    """The option a token names on this command, so its value is not read as a command."""
    name = token.split("=", 1)[0]
    for parameter in command.params:
        if isinstance(parameter, click.Option) and name in (
            *parameter.opts,
            *parameter.secondary_opts,
        ):
            return parameter
    return None


def command_label(argv: list[str] | None) -> str:
    """The command a set of arguments names, for a metric label.

    The label is resolved against the command tree rather than read off the arguments, so
    an option's value never becomes part of it: `--db /srv/cogwright.db customer list` is
    `customer.list`, not a filesystem path. The group and the subcommand are enough to
    tell `report jobs` from `report aging` without putting a serial number in a label.
    """
    # The console entry point passes no arguments at all: the command it names is the one
    # the operator typed, which is in sys.argv. Without this every real run was counted
    # under the label "none" while every test, which passes its arguments, looked right.
    arguments = list(sys.argv[1:] if argv is None else argv)
    if not arguments:
        return "none"
    # Imported here: the CLI imports this module, and the label needs the command tree.
    from cogwright.cli.main import cli as root

    context = click.Context(root, info_name="cogwright")
    command: click.Command = root
    path: list[str] = []
    index = 0
    while index < len(arguments):
        token = arguments[index]
        index += 1
        if token.startswith("-"):
            option = _option_named(command, token)
            if option is not None and not option.is_flag and option.nargs == 1:
                index += 1  # the option's value is a value, not a command
            continue
        if not isinstance(command, click.Group):
            continue
        child = command.get_command(context, token)
        if child is None:
            continue
        path.append(token)
        context = click.Context(child, info_name=token, parent=context)
        command = child
    return ".".join(path) if path else "none"


def observe(command: str, status: int, seconds: float) -> None:
    """Record one finished command."""
    COMMANDS.labels(command=command, status=str(status)).inc()
    DURATION.labels(command=command).observe(seconds)


def record(database: Database, *, command: str, status: int, seconds: float) -> None:
    """Add one finished command to the durable counters.

    Called with the database open for the command that just ran, so the numbers a scrape
    reads belong to every process that used the file, not only the one serving.
    """
    database.execute(
        """
        INSERT INTO command_metrics (command, status, runs, seconds_total, updated_at)
        VALUES (?, ?, 1, ?, ?)
        ON CONFLICT (command, status) DO UPDATE
           SET runs = runs + 1,
               seconds_total = seconds_total + excluded.seconds_total,
               updated_at = excluded.updated_at
        """,
        (command, str(status), seconds, to_iso(SystemClock().now())),
    )


def render_from(database: Database) -> bytes:
    """The counters in the Prometheus text format, read from the database."""
    lines = [
        "# HELP cogwright_commands_total Commands run, by command and how they ended.",
        "# TYPE cogwright_commands_total counter",
    ]
    seconds = [
        "# HELP cogwright_command_seconds_total Wall time commands took, by command.",
        "# TYPE cogwright_command_seconds_total counter",
    ]
    for row in database.query(
        "SELECT command, status, runs, seconds_total FROM command_metrics ORDER BY command, status"
    ):
        labels = f'command="{row["command"]}",status="{row["status"]}"'
        lines.append(f"cogwright_commands_total{{{labels}}} {int(row['runs'])}")
        seconds.append(
            f'cogwright_command_seconds_total{{command="{row["command"]}"}} '
            f"{float(row['seconds_total']):.6f}"
        )
    return ("\n".join(lines + seconds) + "\n").encode()


def render_metrics() -> bytes:
    """The registry as Prometheus text, ready to serve."""
    return generate_latest(REGISTRY)


__all__ = [
    "COMMANDS",
    "DURATION",
    "REGISTRY",
    "command_label",
    "observe",
    "record",
    "render_from",
    "render_metrics",
]
