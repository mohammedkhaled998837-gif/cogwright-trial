"""The command surface: what the parser accepts and what the documentation promises.

A command that is documented but not wired, or wired but never run through the parser,
is the gap this file exists to close. Every assertion here goes through a real argument
list, not through the service behind the command.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from cogwright.cli.main import cli, invoke

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "commands.md"
CHANGELOG = ROOT / "CHANGELOG.md"
COMMAND_LINE = re.compile(r"^\| `cogwright ([a-z0-9 -]+)` \|", re.MULTILINE)


def documented() -> list[str]:
    """Every command path the reference promises."""
    return COMMAND_LINE.findall(DOC.read_text(encoding="utf-8"))


def wired() -> list[str]:
    """Every command path the parser resolves, collected by walking the parser itself."""
    found: list[str] = []

    def walk(command: click.Command, prefix: str) -> None:
        if isinstance(command, click.Group):
            context = click.Context(command)
            for name in command.list_commands(context):
                child = command.get_command(context, name)
                if child is not None:
                    walk(child, f"{prefix}{name} ")
        else:
            found.append(prefix.strip())

    walk(cli, "")
    return found


def test_the_reference_and_the_parser_list_the_same_commands() -> None:
    assert sorted(documented()) == sorted(wired())


def test_every_documented_command_resolves_in_the_parser() -> None:
    for path in documented():
        command: click.Command | None = cli
        for token in path.split():
            assert isinstance(command, click.Group), f"{path}: {token} is not a group"
            command = command.get_command(click.Context(command), token)
            assert command is not None, f"{path}: {token} is not a command"


@pytest.mark.parametrize("path", documented())
def test_every_documented_command_answers_its_own_help(
    path: str, capsys: pytest.CaptureFixture[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`--help` through the real entry point: if it is not wired, this fails."""
    monkeypatch.setenv("COGWRIGHT_DB", str(tmp_path / "surface.db"))
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")

    status = invoke([*shlex.split(path), "--help"])

    assert status == 0
    assert shlex.split(path)[-1] in capsys.readouterr().out


def test_a_command_named_in_the_changelog_is_a_command_that_exists() -> None:
    """Anything the changelog tells an operator to type has to be reachable."""
    text = CHANGELOG.read_text(encoding="utf-8")
    named = set(re.findall(r"`cogwright ([a-z][a-z0-9-]*(?: [a-z][a-z0-9-]*)*)`", text))
    known = {tuple(path.split()) for path in wired()}

    missing = sorted(path for path in named if tuple(path.split()) not in known)
    assert missing == []


def test_the_cli_reports_its_own_name_and_version(capsys: pytest.CaptureFixture[str]) -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["--version"])

    assert result.exit_code == 0
    assert "cogwright" in result.output
