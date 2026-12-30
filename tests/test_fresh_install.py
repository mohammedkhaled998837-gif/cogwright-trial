"""The fresh-install gate: the package must work in an environment that has nothing in it.

The development environment has been growing since the first commit, so it can hide a module
the wheel does not carry or an import that only resolves because a tool pulled it in. These
tests hold the shape of the gate: a new environment, an editable install with the development
extra, and the whole suite run against that install - in that order, and stopping at the first
step that fails.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "fresh_install.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("fresh_install_script", SCRIPT)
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

    def __init__(self, fail_at: str | None = None) -> None:
        self.fail_at = fail_at
        self.commands: list[list[str]] = []

    def __call__(
        self,
        command: Sequence[str],
        where: Path,  # noqa: ARG002 - the signature is the contract
    ) -> subprocess.CompletedProcess[str]:
        self.commands.append(list(command))
        joined = " ".join(command)
        if self.fail_at is not None and self.fail_at in joined:
            return _result(1, stderr=f"{self.fail_at} exploded")
        return _result(0)


def test_the_gate_builds_an_environment_installs_and_runs_the_suite(tmp_path: Path) -> None:
    """Three steps, in the order that proves the package, not the development machine."""
    recorder = Recorder()
    assert _load().problems(tmp_path, tmp_path / "venv", recorder) == []
    executable = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    python = str(tmp_path / "venv" / executable)
    assert recorder.commands[1][:4] == [python, "-m", "pip", "install"]
    assert recorder.commands[2][0] == python
    names = [" ".join(command) for command in recorder.commands]
    assert "-m venv" in names[0]
    assert "--editable .[dev]" in names[1]
    assert names[2].endswith("-m pytest -q")


def test_the_install_uses_the_development_extra(tmp_path: Path) -> None:
    """Without the extra the suite cannot run, and the gate would prove nothing."""
    recorder = Recorder()
    _load().problems(tmp_path, tmp_path / "venv", recorder)
    assert _load().EXTRAS == ".[dev]"
    assert ".[dev]" in " ".join(recorder.commands[1])


def test_a_failing_install_stops_before_the_suite(tmp_path: Path) -> None:
    recorder = Recorder(fail_at="pip install")
    found = _load().problems(tmp_path, tmp_path / "venv", recorder)
    assert found and found[0].startswith("install:")
    assert len(recorder.commands) == 2


def test_a_failing_suite_is_a_problem(tmp_path: Path) -> None:
    recorder = Recorder(fail_at="-m pytest")
    found = _load().problems(tmp_path, tmp_path / "venv", recorder)
    assert found and found[0].startswith("suite:")


def test_a_failing_environment_is_a_problem(tmp_path: Path) -> None:
    recorder = Recorder(fail_at="-m venv")
    found = _load().problems(tmp_path, tmp_path / "venv", recorder)
    assert found and found[0].startswith("venv:")
    assert len(recorder.commands) == 1
