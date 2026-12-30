"""Every command, run once with the least it will accept, has to answer.

The cheapest guard there is against a documented command that is broken: build the
smallest legal argument list from the parser itself, run the command, and insist on an
answer - a documented exit status and a machine-readable error - rather than a traceback.
A new command is covered the moment it is registered.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import click
import pytest

from cogwright.cli.main import cli, invoke


def _leaves(command: click.Command, prefix: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    if isinstance(command, click.Group):
        found: list[tuple[str, ...]] = []
        for name in command.list_commands(None):  # type: ignore[arg-type]
            child = command.get_command(None, name)  # type: ignore[arg-type]
            if child is not None:
                found.extend(_leaves(child, (*prefix, name)))
        return found
    return [prefix]


def _value_for(parameter: click.Parameter, where: Path) -> str:
    """A value the parser will accept for one option or argument."""
    kind = parameter.type
    if isinstance(kind, click.Choice):
        return str(kind.choices[0])
    if isinstance(kind, click.Path):
        return str(where)
    if kind.name in ("integer", "float"):
        return "1"
    return "x"


#: A server does not answer and stop: it is covered by its own test, which starts it,
#: asks for /health and stops it with SIGTERM.
LONG_RUNNING = {("serve",)}


def _arguments_for(command: click.Command, where: Path) -> list[str]:
    """The least a command will accept: every required option and argument, nothing else.

    A command that asks "are you sure" gets its `--yes`: the question is not part of what
    the command needs, and answering it in a test would only test the prompt.
    """
    arguments: list[str] = []
    for parameter in command.params:
        if isinstance(parameter, click.Option) and "--yes" in parameter.opts:
            arguments.append("--yes")
    for parameter in command.params:
        if not parameter.required:
            continue
        if isinstance(parameter, click.Option):
            name = parameter.opts[0]
            arguments.extend([name, _value_for(parameter, where)])
        elif isinstance(parameter, click.Argument):
            arguments.append(_value_for(parameter, where))
    return arguments


def _commands() -> list[tuple[str, ...]]:
    return [path for path in _leaves(cli) if path not in LONG_RUNNING]


@pytest.mark.parametrize("path", _commands(), ids=[" ".join(path) for path in _commands()])
def test_a_command_answers_instead_of_raising(
    path: tuple[str, ...],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("COGWRIGHT_DB", str(tmp_path / "answers.db"))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "ops")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")
    command: Any = cli
    for token in path:
        command = command.get_command(None, token)
    arguments = _arguments_for(command, tmp_path / "file.csv")

    status = invoke([*path, *arguments])
    captured = capsys.readouterr()

    assert status in (0, 1, 2), f"{' '.join(path)} exited {status}"
    if status != 0:
        assert '"error"' in captured.err, f"{' '.join(path)} failed without a reason"
        assert '"internal_error"' not in captured.err, (
            f"{' '.join(path)} crashed instead of answering: {captured.err[:400]}"
        )


def _seed(capsys: pytest.CaptureFixture[str]) -> None:
    """A shop with one customer, one machine and one job, so commands have something."""
    site = [
        "site",
        "create",
        "--customer",
        "ACME",
        "--code",
        "MAIN",
        "--name",
        "Main",
        "--country",
        "EG",
    ]
    for arguments in (
        ["customer", "create", "--code", "ACME", "--name", "Acme Water"],
        site,
        [
            "equipment",
            "model-register",
            "--manufacturer",
            "Grundfos",
            "--model-code",
            "NK-65",
            "--service-interval",
            "4000",
        ],
    ):
        assert invoke(arguments) == 0, capsys.readouterr().err
    capsys.readouterr()  # the tables the seeding printed are not the answer we want
    assert invoke(["site", "list", "--customer", "ACME", "--json"]) == 0
    site_id = json.loads(capsys.readouterr().out)[0]["id"]
    assert (
        invoke(
            [
                "equipment",
                "unit-register",
                "--model",
                "NK-65",
                "--site",
                site_id,
                "--serial",
                "SN-1",
                "--commissioned",
                "2023-01-01",
            ]
        )
        == 0
    ), capsys.readouterr().err
    assert invoke(["work-order", "open", "--unit", "SN-1", "--fault", "seal leaking"]) == 0
    capsys.readouterr()


def test_every_command_answers_on_a_database_that_has_a_shop_in_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same guard with data present: the success paths answer too, and none crash."""
    monkeypatch.setenv("COGWRIGHT_DB", str(tmp_path / "seeded.db"))
    monkeypatch.setenv("COGWRIGHT_ACTOR", "ops")
    monkeypatch.setenv("COGWRIGHT_LOG_LEVEL", "error")
    _seed(capsys)

    crashed: list[str] = []
    for path in _commands():
        command: Any = cli
        for token in path:
            command = command.get_command(None, token)
        status = invoke([*path, *_arguments_for(command, tmp_path / "file.csv")])
        captured = capsys.readouterr()
        if status not in (0, 1, 2) or '"internal_error"' in captured.err:
            crashed.append(f"{' '.join(path)}: exit {status} {captured.err[:200]}")

    assert crashed == []
