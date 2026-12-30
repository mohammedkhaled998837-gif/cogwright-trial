"""What the technician found and with what: intake findings and instruments used."""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.enums import DefectCode, Severity, parse_enum
from cogwright.specs.errors import NoResultError

DEFECTS = [member.value for member in DefectCode]
SEVERITIES = [member.value for member in Severity]


def register(group: click.Group) -> None:
    """Attach the evidence commands to the work-order group."""
    for command in (finding_command, findings_command, tool_use_command):
        group.add_command(command)


@click.command("finding")
@click.argument("number")
@click.option(
    "--code",
    "code_text",
    required=True,
    type=click.Choice(DEFECTS),
    help="Defect code from the shop's vocabulary.",
)
@click.option(
    "--severity",
    "severity_text",
    required=True,
    type=click.Choice(SEVERITIES),
    help="How bad the defect is.",
)
@click.option("--description", required=True, help="What the technician saw.")
@click.option("--json", "as_json", is_flag=True, help="Emit the job and finding as JSON.")
@click.pass_context
def finding_command(
    ctx: click.Context,
    number: str,
    code_text: str,
    severity_text: str,
    description: str,
    as_json: bool,
) -> None:
    """Record one intake finding against a job."""
    with runtime_from(ctx) as runtime:
        service = runtime.work_orders()
        order = service.by_number(number)
        order, finding = service.record_finding(
            order.id,
            actor=runtime.settings.actor,
            defect_code=parse_enum(DefectCode, code_text, field="code"),
            severity=parse_enum(Severity, severity_text, field="severity"),
            description=description,
        )
    if as_json:
        emit_json({"work_order": order.to_json(), "finding": finding.to_json()}, sys.stdout)
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["work order", order.number],
            ["state", order.state.value],
            ["finding", finding.id],
            ["code", finding.defect_code.value],
            ["severity", finding.severity.value],
            ["recorded by", finding.recorded_by],
        ],
        sys.stdout,
    )


@click.command("findings")
@click.argument("number")
@click.option("--json", "as_json", is_flag=True, help="Emit the findings as JSON.")
@click.pass_context
def findings_command(ctx: click.Context, number: str, as_json: bool) -> None:
    """List the findings recorded on a job."""
    with runtime_from(ctx) as runtime:
        service = runtime.work_orders()
        order = service.by_number(number)
        findings = service.findings(order.id)
    if as_json:
        emit_json([finding.to_json() for finding in findings], sys.stdout)
    elif findings:
        emit_table(
            ["CODE", "SEVERITY", "DESCRIPTION", "RECORDED BY"],
            [
                [f.defect_code.value, f.severity.value, f.description, f.recorded_by]
                for f in findings
            ],
            sys.stdout,
        )
    if not findings:
        raise NoResultError("that job has no recorded findings yet", number=number)


@click.command("tool")
@click.argument("number")
@click.option("--tool", "serial", required=True, help="Serial number of the instrument used.")
@click.option("--on", "used_on", required=True, help="The day it was used.")
@click.option("--json", "as_json", is_flag=True, help="Emit the recorded use as JSON.")
@click.pass_context
def tool_use_command(
    ctx: click.Context, number: str, serial: str, used_on: str, as_json: bool
) -> None:
    """Record an instrument used on a job."""
    with runtime_from(ctx) as runtime:
        service = runtime.work_orders()
        order = service.by_number(number)
        use = runtime.tools().record_use(
            order.id, actor=runtime.settings.actor, serial=serial, used_on=used_on
        )
    if as_json:
        emit_json(use.to_json(), sys.stdout)
        return
    emit_table(
        ["JOB", "TOOL", "USED ON", "RECORDED BY"],
        [[number, serial, use.used_on, use.recorded_by]],
        sys.stdout,
    )
