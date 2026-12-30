"""The console entry point, run as the operator runs it.

Every other test calls `invoke()` with an argument list. The entry point does not: it reads
`sys.argv`, and twice that difference hid a defect that the whole suite was blind to. These
tests start a real process per command group and read what comes back.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# Python can't open a socket or read random numbers on Windows without this one.
WINDOWS_NEEDS = {name: os.environ[name] for name in ("SYSTEMROOT",) if name in os.environ}
GROUPS = sorted(
    set(
        re.findall(
            r"^\| `cogwright ([a-z][a-z-]*)",
            (ROOT / "docs" / "commands.md").read_text(encoding="utf-8"),
            re.MULTILINE,
        )
    )
)


def _run(*arguments: str, env_db: Path | None = None) -> subprocess.CompletedProcess[str]:
    environment = {
        "PATH": "/usr/bin:/bin",
        **WINDOWS_NEEDS,
        "PYTHONPATH": str(ROOT / "src"),
        "COGWRIGHT_ACTOR": "ops",
        "COGWRIGHT_LOG_LEVEL": "error",
    }
    if env_db is not None:
        environment["COGWRIGHT_DB"] = str(env_db)
    return subprocess.run(
        [sys.executable, "-m", "cogwright.cli.main", *arguments],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env=environment,
        check=False,
    )


def test_the_entry_point_answers_for_the_root_command() -> None:
    result = _run("--help")

    assert result.returncode == 0
    assert "cogwright" in result.stdout.lower()


@pytest.mark.parametrize("group", GROUPS)
def test_every_group_answers_from_a_real_process(group: str) -> None:
    result = _run(group, "--help")

    assert result.returncode == 0, result.stderr
    assert group in result.stdout


def test_a_real_process_writes_its_counter_under_its_own_name(tmp_path: Path) -> None:
    database = tmp_path / "console.db"
    result = _run("--db", str(database), "doctor", "--json", env_db=tmp_path / "unused.db")

    assert result.returncode == 0, result.stderr
    import sqlite3

    rows = sqlite3.connect(database).execute("SELECT command FROM command_metrics").fetchall()
    assert [row[0] for row in rows] == ["doctor"]


def test_the_installed_command_is_the_module_entry_point() -> None:
    """`cogwright` on PATH has to be the same function the tests run."""
    declared = re.search(
        r"^cogwright = \"([^\"]+)\"$",
        (ROOT / "pyproject.toml").read_text(encoding="utf-8"),
        re.MULTILINE,
    )

    assert declared is not None, "the console script is not declared"
    module_path, function = declared.group(1).split(":")
    assert (module_path, function) == ("cogwright.cli.main", "main")


def _run_with(
    executable: str, *arguments: str, env_db: Path | None = None
) -> subprocess.CompletedProcess[str]:
    environment = {
        "PATH": "/usr/bin:/bin",
        **WINDOWS_NEEDS,
        "PYTHONPATH": str(ROOT / "src"),
        "COGWRIGHT_ACTOR": "ops",
        "COGWRIGHT_LOG_LEVEL": "error",
    }
    if env_db is not None:
        environment["COGWRIGHT_DB"] = str(env_db)
    return subprocess.run(
        [sys.executable, *executable.split(), *arguments],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env=environment,
        check=False,
    )


@pytest.mark.parametrize("style", ["-m cogwright", "-m cogwright.cli.main"])
def test_the_module_form_returns_the_documented_status(style: str, tmp_path: Path) -> None:
    """A failing command has to leave a failing status behind it."""
    failed = _run_with(style, "work-order", "show", "WO-2026-99999", env_db=tmp_path / "a.db")
    worked = _run_with(style, "--version", env_db=tmp_path / "b.db")

    assert worked.returncode == 0, worked.stderr
    assert failed.returncode == 2, failed.stderr


@pytest.mark.parametrize(
    ("arguments", "status"),
    [
        (["customer", "list"], 1),  # answered, and the answer is "nothing"
        (["report", "overdue"], 1),
        (["customer", "show", "NOPE"], 2),  # no answer exists
        (["customer", "create", "--code", "A", "--name", "B", "--currency", "XX"], 2),
        (["billing", "invoice", "WO-2026-99999"], 2),
        (["--version"], 0),
    ],
)
def test_the_documented_status_is_the_status_a_process_returns(
    arguments: list[str], status: int, tmp_path: Path
) -> None:
    """The exit status is the interface; this reads it from a real process."""
    result = _run("--db", str(tmp_path / "status.db"), *arguments)

    assert result.returncode == status, result.stderr
    if status != 0:
        assert '"exit_status"' in result.stderr
