"""The documentation is executed, not trusted.

Two guards live here: every command the runbook shows is run against a fresh
database, and the command table in the README must name exactly the groups the CLI
actually registers. A documented flag that no longer parses fails the first guard; a
group added without a line in the README fails the second.
"""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path

import pytest

from cogwright.cli.main import cli, invoke
from cogwright.store.migrations import MIGRATIONS

DOCS = Path(__file__).resolve().parent.parent / "docs"
README = Path(__file__).resolve().parent.parent / "README.md"


def _strip_comment(line: str) -> str:
    """Drop a trailing `# ...` note, which is documentation rather than an argument."""
    marker = line.find(" #")
    return (line if marker == -1 else line[:marker]).strip()


def _logical_lines(text: str) -> list[str]:
    """Join backslash continuations so a wrapped command is one command."""
    joined: list[str] = []
    buffer = ""
    for line in text.splitlines():
        stripped = _strip_comment(line)
        buffer = f"{buffer} {stripped}" if buffer else stripped
        if buffer.endswith("\\"):
            buffer = buffer[:-1].rstrip()
            continue
        joined.append(buffer)
        buffer = ""
    if buffer:
        joined.append(buffer)
    return joined


def _runbook_commands() -> list[list[str]]:
    """Every `cogwright ...` line in the runbook, as argument lists."""
    text = (DOCS / "runbook.md").read_text(encoding="utf-8")
    return [shlex.split(line)[1:] for line in _logical_lines(text) if line.startswith("cogwright ")]


def test_the_runbook_documents_a_usable_number_of_commands() -> None:
    assert len(_runbook_commands()) >= 12


def test_every_documented_command_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("COGWRIGHT_DB", str(tmp_path / "runbook.db"))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "runbook")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")
    _seed_the_shop(capsys)
    for arguments in _runbook_commands():
        # The runbook writes backups under /backup, which is the deployment's path;
        # the test redirects it into its own directory.
        arguments = [str(argument).replace("/backup/", f"{tmp_path}/") for argument in arguments]
        code = invoke(arguments)
        # A report on a fresh database answers "nothing yet", which is a real answer
        # (status 1), and so does a list of instruments whose calibration is not about
        # to lapse. Anything that writes must succeed outright, and nothing may fail
        # with status 2 - that would mean the documented flags no longer parse.
        answers_nothing = arguments[0] == "report" or arguments[:2] == ["tool", "due"]
        acceptable = {0, 1} if answers_nothing else {0}
        assert code in acceptable, f"{' '.join(arguments)} exited {code}: {capsys.readouterr().err}"

    for name in ("book.csv", "invoices.csv", "payments.csv"):
        assert (tmp_path / name).is_file()


def _seed_the_shop(capsys: pytest.CaptureFixture[str]) -> None:
    """The prerequisites the runbook names, created through the documented commands."""
    assert invoke(["customer", "create", "--code", "ACME", "--name", "Acme Water", "--json"]) == 0
    capsys.readouterr()
    assert (
        invoke(
            [
                "site",
                "create",
                "--customer",
                "ACME",
                "--code",
                "MAIN",
                "--name",
                "Main plant",
                "--country",
                "EG",
                "--json",
            ]
        )
        == 0
    )
    site = json.loads(capsys.readouterr().out)
    assert (
        invoke(
            [
                "equipment",
                "model-register",
                "--manufacturer",
                "Grundfos",
                "--model-code",
                "NK-65",
                "--service-interval",
                "4000",
            ]
        )
        == 0
    )
    capsys.readouterr()
    registered = invoke(
        [
            "equipment",
            "unit-register",
            "--model",
            "NK-65",
            "--site",
            site["id"],
            "--serial",
            "SN-1001",
            "--commissioned",
            "2025-06-01",
        ]
    )
    assert registered == 0, capsys.readouterr().err
    capsys.readouterr()
    assert invoke(["catalogue", "rate-set", "--class", "standard", "--hourly", "45.00"]) == 0
    assert (
        invoke(
            [
                "catalogue",
                "part-add",
                "--sku",
                "BRG-6205",
                "--name",
                "Ball bearing 6205",
                "--class",
                "bearing",
                "--cost",
                "12.50",
                "--price",
                "21.00",
                "--stock",
                "10",
            ]
        )
        == 0
    )
    capsys.readouterr()


def test_the_readme_command_table_matches_the_registered_groups() -> None:
    text = README.read_text(encoding="utf-8")
    table = re.findall(r"^\| `([a-z-]+)` \|", text, re.MULTILINE)
    assert set(table) == set(cli.commands)
    assert len(table) == len(cli.commands)


WALKTHROUGH = re.compile(r"## A job from start to finish\n\n```bash\n(.*?)```", re.DOTALL)


def _walkthrough_commands() -> list[str]:
    """Every command in the README walkthrough, in order, comments dropped."""
    found = WALKTHROUGH.search(README.read_text(encoding="utf-8"))
    assert found is not None, "the walkthrough section is gone from the README"
    return [
        line.strip()
        for line in found.group(1).splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def test_the_walkthrough_is_a_list_of_cogwright_commands() -> None:
    commands = _walkthrough_commands()

    assert len(commands) >= 10
    assert all(command.startswith("cogwright ") for command in commands)
    currencies = [
        shlex.split(command)[shlex.split(command).index("--currency") + 1]
        for command in commands
        if "--currency" in command
    ]
    assert currencies and set(currencies) == {"USD"}


def test_readme_status_tracks_the_schema_without_a_stale_test_count() -> None:
    text = " ".join(README.read_text(encoding="utf-8").lower().split())
    assert f"migrations 1 to {MIGRATIONS[-1].version}," in text
    assert not re.search(r"\b[\d,]+ tests\b", text)
    assert "an an unexpected" not in text


def test_the_walkthrough_runs_from_start_to_finish(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The walkthrough was wrong for months because nothing executed it."""
    monkeypatch.setenv("COGWRIGHT_DB", str(tmp_path / "walkthrough.db"))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "owner")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")

    site_id = ""
    for command in _walkthrough_commands():
        argv = [argument.replace("<site-id>", site_id) for argument in shlex.split(command)[1:]]
        status = invoke(argv)
        printed = capsys.readouterr()
        assert status == 0, f"{command} exited {status}: {printed.err}"
        if argv[:2] == ["site", "create"]:
            # The walkthrough writes the placeholder `<site-id>`, so the id comes from the
            # listing rather than from the line itself.
            assert invoke(["site", "list", "--customer", "ACME", "--json"]) == 0
            site_id = json.loads(capsys.readouterr().out)[0]["id"]
    assert site_id

    assert invoke(["billing", "quotations", "WO-2026-00001", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)) >= 1
