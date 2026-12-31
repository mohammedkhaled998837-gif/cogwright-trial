"""The command line entry point and the exit-code contract.

Exit statuses are part of the interface:

* ``0`` the question was answered and the answer is positive;
* ``1`` the question was answered, but the answer is negative - an empty listing,
  a rule that forbids the change;
* ``2`` the input or the environment was unusable, so no answer exists.

Every failure is also printed as JSON on stderr, so a script can read the code
without parsing prose.
"""

from __future__ import annotations

import sys
import time
from dataclasses import replace
from pathlib import Path

import click

from cogwright import __version__
from cogwright.cli import telemetry
from cogwright.cli.commands import backup as backup_commands
from cogwright.cli.commands import billing as billing_commands
from cogwright.cli.commands import catalogue as catalogue_commands
from cogwright.cli.commands import collections as collections_commands
from cogwright.cli.commands import condition as condition_commands
from cogwright.cli.commands import customer as customer_commands
from cogwright.cli.commands import data as data_commands
from cogwright.cli.commands import equipment as equipment_commands
from cogwright.cli.commands import purchasing as purchase_commands
from cogwright.cli.commands import report as report_commands
from cogwright.cli.commands import serve as serve_commands
from cogwright.cli.commands import site as site_commands
from cogwright.cli.commands import tool as tool_commands
from cogwright.cli.commands import workorder as workorder_commands
from cogwright.cli.doctor import doctor_command
from cogwright.cli.render import emit_json
from cogwright.cli.runtime import Runtime
from cogwright.config import Settings
from cogwright.logging_setup import configure, get_logger
from cogwright.observability.metrics import command_label, observe
from cogwright.specs.errors import CogwrightError, ExitStatus
from cogwright.specs.ids import new_ulid

CONTEXT_SETTINGS = {"help_option_names": ["-h", "--help"], "max_content_width": 100}


@click.group(context_settings=CONTEXT_SETTINGS)
@click.version_option(version=__version__, prog_name="cogwright")
@click.option(
    "--db",
    "db_path",
    type=click.Path(dir_okay=False, path_type=Path),
    default=None,
    help="Database file. Defaults to $COGWRIGHT_DB or ./cogwright.db.",
)
@click.option(
    "--actor",
    default=None,
    help="Name recorded on every audited write. Defaults to $COGWRIGHT_ACTOR.",
)
@click.option(
    "--timezone",
    "timezone",
    default=None,
    help="The shop's calendar zone, such as Africa/Cairo. Defaults to $COGWRIGHT_TZ or UTC.",
)
@click.option(
    "--log-level",
    type=click.Choice(["debug", "info", "warning", "error"]),
    default=None,
    help="Diagnostic verbosity on stderr. Defaults to $COGWRIGHT_LOG_LEVEL or info.",
)
@click.pass_context
def cli(
    ctx: click.Context,
    db_path: Path | None,
    actor: str | None,
    timezone: str | None,
    log_level: str | None,
) -> None:
    """Cogwright: service-centre control for rotating equipment."""
    # Command-line flags win over the environment; everything the flags do not
    # mention (tax rate, quotation validity) comes straight from the environment.
    settings = replace(
        Settings.from_env(),
        db_path=db_path or Settings.from_env().db_path,
        actor=actor if actor is not None else Settings.from_env().actor,
        timezone=timezone or Settings.from_env().timezone,
        log_level=log_level or Settings.from_env().log_level,
    )
    configure(settings.log_level)
    ctx.obj = settings
    telemetry.remember(settings)


def open_runtime(settings: Settings) -> Runtime:
    """Open the runtime, translating a storage failure into the documented status."""
    return Runtime(settings)


cli.add_command(doctor_command)
cli.add_command(customer_commands.customer_group)
cli.add_command(site_commands.site_group)
cli.add_command(equipment_commands.equipment_group)
cli.add_command(workorder_commands.work_order_group)
cli.add_command(catalogue_commands.catalogue_group)
cli.add_command(billing_commands.billing_group)
cli.add_command(collections_commands.collections_group)
cli.add_command(report_commands.report_group)
cli.add_command(purchase_commands.purchase_group)
cli.add_command(tool_commands.tool_group)
cli.add_command(condition_commands.condition_group)
cli.add_command(backup_commands.backup_group)
cli.add_command(data_commands.export_group)
cli.add_command(data_commands.import_group)
cli.add_command(serve_commands.serve_command)


def invoke(argv: list[str] | None = None) -> int:
    """Run the CLI and return the documented exit status instead of raising it."""
    # A fresh invocation must not inherit the file a previous one resolved: in one process
    # (the tests, an embedded caller) that would count this run in the wrong database.
    telemetry.remember(None)
    started = time.monotonic()
    command = command_label(argv)
    status = _invoke(argv)
    seconds = time.monotonic() - started
    observe(command, status, seconds)
    telemetry.record_metric(telemetry.settings_now(), command, status, seconds)
    return status


_ADJUSTMENT_ARGS = '<invoice> --amount <amount> --reason "correction"'
_CORRECTION_ARGS = {
    "billing.labour": "<job> --technician <name> --class <class> --hours <hours> --on YYYY-MM-DD",
    "billing.part": "<job> --sku <sku> --quantity <quantity> --on YYYY-MM-DD",
    "billing.unbook": '<job> <line-id> --reason "correction"',
    "billing.unfit": '<job> <line-id> --reason "correction"',
    "billing.quote": "<job>",
    "billing.accept": "<job>",
    "billing.invoice": "<job>",
    "billing.void": "<invoice>",
    "billing.supplement": _ADJUSTMENT_ARGS,
    "billing.credit": _ADJUSTMENT_ARGS,
    "billing.refund": _ADJUSTMENT_ARGS,
    "billing.pay": "<invoice> --amount <amount> --on YYYY-MM-DD",
    "work-order.move": '<job> --to <state> --reason "correction"',
}


def _correction_hint(argv: list[str] | None, message: str) -> str:
    """Give the complete syntax when parsing or validation failed before a domain hint."""
    command = command_label(argv)
    if "cogwright " in message or command not in _CORRECTION_ARGS:
        return message
    prefix = ""
    if command in {"billing.unbook", "billing.unfit"}:
        prefix = "cogwright billing lines <job> then "
    elif command in {"billing.pay", "billing.refund", "billing.credit", "billing.void"}:
        prefix = "cogwright billing invoices then "
    syntax = f"cogwright {command.replace('.', ' ')} {_CORRECTION_ARGS[command]}"
    return f"{message.rstrip('.')}. Run {prefix}{syntax}"


def _invoke(argv: list[str] | None = None) -> int:
    logger = get_logger("cogwright.cli")
    try:
        cli.main(args=argv, standalone_mode=False)
    except CogwrightError as failure:
        # The JSON document below is the machine-readable failure; the log line is
        # a debug breadcrumb so stderr stays parseable at the default level.
        logger.debug("command failed", code=failure.code, message=failure.message)
        payload = failure.to_payload()
        payload["message"] = _correction_hint(argv, failure.message)
        emit_json(payload, sys.stderr)
        return int(failure.exit_status)
    except click.ClickException as usage:
        emit_json(
            {
                "error": "usage_error",
                "message": _correction_hint(argv, usage.format_message()),
                "exit_status": int(ExitStatus.UNUSABLE),
            },
            sys.stderr,
        )
        return int(ExitStatus.UNUSABLE)
    except click.exceptions.Abort:  # pragma: no cover - interactive only
        return 130
    except Exception as crash:
        # An unexpected failure is still an answer the caller can act on: exit 2, a
        # reference they can quote, and the traceback in the log where it belongs.
        reference = new_ulid()
        logger.exception(
            "command crashed", reference=reference, command=command_label(argv), exc_info=crash
        )
        telemetry.record_crash(reference, command_label(argv), crash)
        telemetry.report_crash(command_label(argv), crash)
        emit_json(
            {
                "error": "internal_error",
                "message": "the command failed unexpectedly; the log holds the traceback",
                "exit_status": int(ExitStatus.UNUSABLE),
                "context": {"reference": reference},
            },
            sys.stderr,
        )
        return int(ExitStatus.UNUSABLE)
    return int(ExitStatus.OK)


def main(argv: list[str] | None = None) -> None:
    """Console entry point: run the CLI and exit with its status."""
    raise SystemExit(invoke(argv))


if __name__ == "__main__":  # pragma: no cover - console entry point
    main()
