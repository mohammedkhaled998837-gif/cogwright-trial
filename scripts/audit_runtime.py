"""Audit what ships, not what builds it.

An audit over the development environment is red for reasons the user never meets: the
linters, the test runner and the vulnerability scanner itself carry their own dependencies,
and one of those can sit on a CVE with no fixed release for the Python versions this package
supports. A permanently red audit is not a warning, it is noise, and noise is ignored.

So the audit runs over the runtime set - the packages installed with the package - exported
from the lock file without the development group. A finding there is real and stops the
build. Anything else is recorded in SECURITY.md with its name, its advisory and why it never
reaches a user.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

#: The export that keeps the development group out: no test runner, no linter, no scanner.
EXPORT: tuple[str, ...] = (
    "uv",
    "export",
    "--no-dev",
    "--no-emit-project",
    "--no-hashes",
    "--format",
    "requirements-txt",
    "--output-file",
)

#: The audit itself, strict so an advisory without a fix still fails. It runs as a module of
#: the interpreter that owns the environment, so the tool and the audit agree on the target.
AUDIT: tuple[str, ...] = (
    sys.executable,
    "-m",
    "pip_audit",
    "--strict",
    "--progress-spinner",
    "off",
    "-r",
)

Runner = Callable[[Sequence[str], Path], "subprocess.CompletedProcess[str]"]


def _run(command: Sequence[str], where: Path) -> subprocess.CompletedProcess[str]:
    """Run one step and keep everything it printed."""
    return subprocess.run(list(command), cwd=where, capture_output=True, text=True, check=False)


def _tail(result: subprocess.CompletedProcess[str]) -> str:
    """The last thing a failing step said, for the operator reading the log."""
    lines = (result.stdout + result.stderr).strip().splitlines()
    return lines[-1] if lines else f"exit {result.returncode}"


def runtime_set(root: Path, work: Path, runner: Runner = _run) -> tuple[list[str], str | None]:
    """The requirements that ship with the package, and why they could not be read."""
    target = work / "requirements.txt"
    result = runner([*EXPORT, str(target)], root)
    if result.returncode != 0:
        return [], f"export: {_tail(result)}"
    lines = [
        line.strip()
        for line in target.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith(("#", " "))
    ]
    return lines, None


def problems(root: Path, work: Path, runner: Runner = _run) -> tuple[list[str], list[str]]:
    """The runtime set and every advisory in it; an empty second list is a clean audit."""
    requirements, error = runtime_set(root, work, runner)
    if error is not None:
        return requirements, [error]
    if not requirements:
        return requirements, ["export: the runtime set is empty"]
    audit = runner([*AUDIT, str(work / "requirements.txt")], root)
    if audit.returncode != 0:
        return requirements, [f"audit: {_tail(audit)}"]
    return requirements, []


def main(argv: list[str] | None = None, root: Path | None = None, runner: Runner = _run) -> int:
    parser = argparse.ArgumentParser(description="Audit the runtime dependency set.")
    parser.add_argument("--export-only", action="store_true", help="print the runtime set and stop")
    arguments = parser.parse_args(argv)
    where = Path.cwd() if root is None else root
    if arguments.export_only:
        with tempfile.TemporaryDirectory() as scratch:
            requirements, error = runtime_set(where, Path(scratch), runner)
        if error is not None:
            print(f"refused: audit: {error}")
            return 1
        print("\n".join(requirements))
        return 0
    with tempfile.TemporaryDirectory() as scratch:
        requirements, found = problems(where, Path(scratch), runner)
    for problem in found:
        print(f"refused: audit: {problem}")
    if found:
        return 1
    print(f"audit: {len(requirements)} runtime requirements, no advisories")
    return 0


if __name__ == "__main__":
    sys.exit(main())
