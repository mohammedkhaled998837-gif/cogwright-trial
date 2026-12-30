"""The gate map: every local gate is enforced twice, and nothing else is enforced once.

A gate that blocks CI but not the tag is a tag on a red tree; a gate that blocks the tag but
not CI is a push nobody stops. So the local gates - the ones that run with no network and no
container engine - must appear in both places with the same numbers, the CI-only gates must
appear in the workflow alone, and `continue-on-error` may sit only on the one gate that is red
by a recorded decision.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "scripts" / "release.py"
WORKFLOWS = ROOT / ".github" / "workflows"

#: Every gate that runs on this machine without the network, and the flag that names it in
#: a workflow step. Both sides must carry each of these.
LOCAL_GATES = {
    "tests": "--cov-fail-under=97",
    "lint": "ruff check .",
    "format": "ruff format --check",
    "types": "mypy",
    "security": "ruff check --select S",
    # The install gate names itself in the workflow rather than a bare command, because
    # it is a script the CI job and the release script both run.
    "install": "fresh_install",
}

#: Every gate that needs the network or a container engine. The workflow owns these; the
#: release script must not, and CONTRIBUTING must say why.
CI_ONLY_GATES = {
    "dependency audit": "scripts/audit_runtime.py",
    "package build": "uv build",
    "container": "docker build",
}

#: The one gate that is red by a recorded decision, so it may not block a push.
EXEMPT_FROM_BLOCKING = "Duplication"


def _release() -> ModuleType:
    spec = importlib.util.spec_from_file_location("release_script_for_gates", RELEASE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _workflow_text() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted(WORKFLOWS.glob("*.yml")))


def _gate_commands() -> dict[str, str]:
    return {name: " ".join(command) for name, command in _release().GATES}


def test_every_local_gate_blocks_the_tag() -> None:
    """A gate the workflow enforces is also a gate the release script refuses on."""
    commands = _gate_commands()
    missing = [name for name in LOCAL_GATES if name not in commands]
    assert not missing, f"local gates absent from release.py: {missing}"


def test_every_local_gate_blocks_the_push() -> None:
    """And the other way round: no local gate is enforced only at the tag."""
    text = _workflow_text()
    missing = [flag for flag in LOCAL_GATES.values() if flag not in text]
    assert not missing, f"local gates absent from the workflows: {missing}"


def test_the_local_gates_run_the_same_numbers() -> None:
    """A threshold quoted in one place and not the other is two different gates."""
    text = _workflow_text()
    commands = _gate_commands()
    for name, flag in LOCAL_GATES.items():
        assert flag in commands[name], f"{name} does not run {flag!r}"
        assert flag in text, f"the workflow does not run {flag!r}"


def test_no_ci_only_gate_blocks_the_tag() -> None:
    """The network and the container engine are not on the release machine."""
    commands = " ".join(_gate_commands().values())
    found = [flag for flag in CI_ONLY_GATES.values() if flag in commands]
    assert not found, f"release.py runs CI-only checks: {found}"


def test_the_ci_only_gates_are_documented() -> None:
    """An operator has to be able to read which gates the release machine cannot run."""
    text = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "CI-only" in text, "CONTRIBUTING does not name the CI-only gates"
    missing = [flag for flag in CI_ONLY_GATES.values() if flag not in text]
    assert not missing, f"CONTRIBUTING does not list: {missing}"


def test_only_the_recorded_exception_is_not_blocking() -> None:
    """`continue-on-error` is for a red gate with a reason, not for a gate that keeps failing."""
    jobs = re.split(r"\n  (?=[a-z][a-z0-9_-]*:\n)", _workflow_text())
    loose = []
    for job in jobs:
        if "continue-on-error: true" not in job:
            continue
        names = re.findall(r"^\s+name: (.+)$", job, re.MULTILINE)
        loose.append(names[0] if names else job.splitlines()[0])
    assert loose, "the recorded exception is gone; the guard has nothing to check"
    for job in loose:
        assert EXEMPT_FROM_BLOCKING in job, f"{job} is not the recorded exception"
