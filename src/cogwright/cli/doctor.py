"""`cogwright doctor`: is this database healthy enough to work in?

The command answers four questions a shop asks when something feels wrong: is the
file there and private, is the schema current, is the audit chain intact, and what
is in it. It is also the container health check, so it must never need arguments.
"""

from __future__ import annotations

import sys
from typing import Any

import click

from cogwright.cli.render import emit_json, emit_lines
from cogwright.cli.runtime import Runtime
from cogwright.config import Settings
from cogwright.specs.errors import UnhealthyError
from cogwright.store.integrity_money import money_problems, money_summary
from cogwright.store.migrations import MIGRATIONS, current_version

#: One literal statement per table: a count that cannot be told to count something else.
COUNT_QUERIES = {
    "customers": "SELECT count(*) FROM customers",
    "sites": "SELECT count(*) FROM sites",
    "equipment_models": "SELECT count(*) FROM equipment_models",
    "equipment_units": "SELECT count(*) FROM equipment_units",
    "work_orders": "SELECT count(*) FROM work_orders",
    "parts": "SELECT count(*) FROM parts",
    "invoices": "SELECT count(*) FROM invoices",
    "tools": "SELECT count(*) FROM tools",
    "condition_readings": "SELECT count(*) FROM condition_readings",
}

TABLES = (
    "customers",
    "sites",
    "equipment_models",
    "equipment_units",
    "work_orders",
    "parts",
    "invoices",
    "tools",
    "condition_readings",
)


@click.command("doctor")
@click.option("--json", "as_json", is_flag=True, help="Emit the checks as JSON.")
@click.pass_context
def doctor_command(ctx: click.Context, as_json: bool) -> None:
    """Check the database, the schema and the audit chain."""
    settings = ctx.find_object(Settings)
    if settings is None:  # pragma: no cover - the group always sets it
        raise click.ClickException("settings are missing")
    with Runtime(settings) as runtime:
        payload = inspect(runtime)
    if as_json:
        emit_json(payload, sys.stdout)
    else:
        emit_lines(_summary_lines(payload), sys.stdout)
    if not payload["ok"]:
        raise UnhealthyError(
            "the database needs attention",
            pending_migrations=payload["pending_migrations"],
            audit_ok=payload["audit"]["ok"],
            money_problems=payload["money"]["problems"],
        )


def inspect(runtime: Runtime) -> dict[str, Any]:
    """Everything the command reports, in one place so tests can assert on it."""
    version = current_version(runtime.database)
    pending = [migration.version for migration in MIGRATIONS if migration.version > version]
    verification = runtime.audit.verify()
    counts = {table: int(runtime.database.scalar(COUNT_QUERIES[table]) or 0) for table in TABLES}
    mode = oct(runtime.settings.db_path.stat().st_mode & 0o777)
    money = money_summary(runtime.database)
    problems = money_problems(runtime.database)
    totals = {
        "total_minor": int(money["total_minor"]) if money is not None else 0,
        "paid_minor": int(money["paid_minor"]) if money is not None else 0,
        "credited_minor": int(money["credited_minor"]) if money is not None else 0,
        "written_off_minor": int(money["written_off_minor"]) if money is not None else 0,
        "problems": problems,
    }
    return {
        "database": str(runtime.settings.db_path),
        "mode": mode,
        "schema_version": version,
        "pending_migrations": pending,
        "audit": {
            "entries": verification.checked,
            "ok": verification.ok,
            "first_broken_id": verification.first_broken_id,
        },
        "counts": counts,
        "money": totals,
        "ok": verification.ok and not pending and not problems,
    }


def _summary_lines(payload: dict[str, Any]) -> list[str]:
    counts = payload["counts"]
    audit = payload["audit"]
    return [
        f"database        {payload['database']} ({payload['mode']})",
        f"schema version  {payload['schema_version']} "
        f"({len(payload['pending_migrations'])} pending)",
        f"audit chain     {'intact' if audit['ok'] else 'broken'} over {audit['entries']} entries",
        "records         " + ", ".join(f"{name} {counts[name]}" for name in TABLES),
        "money           "
        + (
            "totals match their rows"
            if not payload["money"]["problems"]
            else f"{len(payload['money']['problems'])} totals disagree with their rows"
        ),
        "status          " + ("healthy" if payload["ok"] else "needs attention"),
    ]
