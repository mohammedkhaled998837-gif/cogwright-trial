"""Install the package into an empty virtual environment and run the suite there.

Every other gate runs in the development environment, which has been growing since the first
commit. A package can pass there and fail for a user: a module the build backend does not
include, an import that only resolves because a tool happens to pull it in, a test that leans
on a package installed months ago at a version nobody pinned. This gate builds the wheel the
way a user gets it, in a virtual environment that has nothing in it, and runs the whole suite
against that install.

It is the one gate that needs the network, because the install downloads the package's
dependencies. Everything else about it is local: no container, no service, no credentials.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

#: The extras a development install carries; the tests need them, so the gate installs them.
EXTRAS = ".[dev]"

Runner = Callable[[Sequence[str], Path], "subprocess.CompletedProcess[str]"]


def _run(command: Sequence[str], where: Path) -> subprocess.CompletedProcess[str]:
    """Run one step and keep everything it printed."""
    return subprocess.run(list(command), cwd=where, capture_output=True, text=True, check=False)


def _tail(result: subprocess.CompletedProcess[str]) -> str:
    """The last thing a failing step said, for the operator reading the log."""
    lines = (result.stdout + result.stderr).strip().splitlines()
    return lines[-1] if lines else f"exit {result.returncode}"


def steps(python: str, where: Path) -> list[tuple[str, list[str]]]:
    """The steps of a fresh install, in the order they must run."""
    interpreter = str(where / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
    return [
        ("venv", [python, "-m", "venv", str(where)]),
        ("install", [interpreter, "-m", "pip", "install", "--quiet", "--editable", EXTRAS]),
        ("suite", [interpreter, "-m", "pytest", "-q"]),
    ]


def problems(root: Path, work: Path, runner: Runner = _run, python: str | None = None) -> list[str]:
    """Every reason the package does not install and pass in an empty environment."""
    interpreter = sys.executable if python is None else python
    found: list[str] = []
    for name, command in steps(interpreter, work):
        result = runner(command, root)
        if result.returncode != 0:
            found.append(f"{name}: {_tail(result)}")
            return found
    return found


def main(argv: list[str] | None = None, root: Path | None = None, runner: Runner = _run) -> int:
    parser = argparse.ArgumentParser(description="Install into an empty venv and run the suite.")
    parser.parse_args(argv)
    where = Path.cwd() if root is None else root
    scratch = Path(tempfile.mkdtemp(prefix="cogwright-fresh-"))
    try:
        found = problems(where, scratch / "venv", runner)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    for problem in found:
        print(f"refused: install: {problem}")
    if found:
        return 1
    print("install: the package installs into an empty environment and its suite passes there")
    return 0


if __name__ == "__main__":
    sys.exit(main())
