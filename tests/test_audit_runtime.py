"""The dependency audit covers what ships, and says so when it cannot.

The audit used to run over the development environment, where the tooling carries advisories
the user never meets - and a permanently red audit is a red that gets ignored. These tests
hold the shape of the fix: the export keeps the development group out, the audit runs against
that exported file, and a red result or an empty set is a problem rather than a pass.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit_runtime.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("audit_runtime_script", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _result(
    returncode: int, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


class Recorder:
    """A stand-in for the shell: it answers each step and remembers what it was asked."""

    def __init__(self, requirements: str = "click==8.5.1\n", audit: int = 0) -> None:
        self.requirements = requirements
        self.audit = audit
        self.commands: list[list[str]] = []

    def __call__(
        self,
        command: Sequence[str],
        where: Path,  # noqa: ARG002 - the signature is the contract
    ) -> subprocess.CompletedProcess[str]:
        self.commands.append(list(command))
        if "export" in command:
            target = Path(command[command.index("--output-file") + 1])
            target.write_text(self.requirements, encoding="utf-8")
            return _result(0)
        return _result(self.audit, stdout="", stderr="found 1 advisory")


def test_the_export_keeps_the_development_group_out(tmp_path: Path) -> None:
    """A test runner or a linter in the audited set is the bug this script exists to fix."""
    recorder = Recorder()
    _load().runtime_set(tmp_path, tmp_path, recorder)
    export = recorder.commands[0]
    assert "--no-dev" in export
    assert "--no-emit-project" in export


def test_the_audit_runs_against_the_exported_file(tmp_path: Path) -> None:
    """Auditing the environment instead of the exported set is the same old red."""
    recorder = Recorder()
    _load().problems(tmp_path, tmp_path, recorder)
    audit = recorder.commands[-1]
    assert "-r" in audit
    assert audit[audit.index("-r") + 1].endswith("requirements.txt")
    assert "--strict" in audit


def test_a_clean_runtime_set_is_no_problem(tmp_path: Path) -> None:
    requirements, found = _load().problems(tmp_path, tmp_path, Recorder())
    assert requirements == ["click==8.5.1"]
    assert found == []


def test_an_advisory_in_the_runtime_set_is_refused(tmp_path: Path) -> None:
    _requirements, found = _load().problems(tmp_path, tmp_path, Recorder(audit=1))
    assert found and "found 1 advisory" in found[0]


def test_an_empty_runtime_set_is_refused(tmp_path: Path) -> None:
    """An empty export would audit nothing and pass, which is worse than failing."""
    _requirements, found = _load().problems(tmp_path, tmp_path, Recorder(requirements=""))
    assert found == ["export: the runtime set is empty"]


def test_export_only_prints_the_set(tmp_path: Path, capsys: object) -> None:
    code = _load().main(["--export-only"], root=tmp_path, runner=Recorder())
    assert code == 0
    printed = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "click==8.5.1" in printed
