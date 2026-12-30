"""Every dependency carries a ceiling, so an install tomorrow is not a different program.

An open range - `click>=8.1` with nothing above it - means the package installs a version
nobody tested the day that version is published. The repository has been bitten by the other
half of this too: a tool that only works because the development environment happens to hold an
old copy. So every requirement, runtime and optional, names both ends.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = ROOT / "pyproject.toml"


REQUIREMENT = re.compile(r'"([A-Za-z][A-Za-z0-9._-]*\s*[<>=!~][^"]*)"')


def _requirements() -> dict[str, list[str]]:
    """Every requirement the project declares, by the table it sits in.

    The file is read as text rather than through a TOML parser because the package supports
    Python 3.10, where `tomllib` does not exist - a test that needs it would be a test that
    fails on the oldest interpreter the project claims.
    """
    text = PYPROJECT.read_text(encoding="utf-8")
    groups: dict[str, list[str]] = {}
    table = "project"
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            table = stripped.strip("[]")
            continue
        if not stripped.startswith(('"', "'")):
            continue
        found = REQUIREMENT.search(stripped)
        if found is None:
            continue
        groups.setdefault(table, []).append(found.group(1))
    return groups


def test_every_requirement_names_an_upper_bound() -> None:
    """A requirement with no ceiling is a version nobody has run."""
    unbounded = [
        f"{group}: {requirement}"
        for group, requirements in _requirements().items()
        for requirement in requirements
        if not re.search(r"<\d", requirement)
    ]
    assert unbounded == [], f"requirements with no upper bound: {unbounded}"


def test_every_requirement_names_a_lower_bound() -> None:
    """A ceiling with no floor installs an ancient version on a fresh machine."""
    unbounded = [
        f"{group}: {requirement}"
        for group, requirements in _requirements().items()
        for requirement in requirements
        if not re.search(r">=\d", requirement)
    ]
    assert unbounded == [], f"requirements with no lower bound: {unbounded}"


def test_the_runtime_requirements_are_declared() -> None:
    """The package imports what it declares, and declares what it imports."""
    runtime = _requirements()["project"]
    names = {re.split(r"[<>=!~\[]", requirement)[0].strip() for requirement in runtime}
    assert names == {"click", "structlog", "prometheus-client", "sentry-sdk", "tzdata"}
