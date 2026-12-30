"""The guard register: which test files hold which guards, and how big the suite is.

Two things went wrong that a green build could not see. A release replaced a test file
instead of extending it, and six guards disappeared without a single failure. A suite that
only ever grows is the cheap defence: the guards are named here, and the number of test
functions has a floor that only a release may raise.

`tests/guards.json` is the register. `tests/test_suite_shape.py` enforces it, and
`scripts/release.py` refuses to tag when the floor is not met, so a release cannot quietly
carry a smaller suite than the one before it.
"""

from __future__ import annotations

import ast
import json
from dataclasses import dataclass
from pathlib import Path

REGISTER = Path("tests/guards.json")
TESTS = Path("tests")


@dataclass(frozen=True)
class Register:
    """What the register says: named guards per file, and the floor on the test count."""

    guards: dict[str, list[str]]
    test_floor: int


def load(root: Path) -> Register:
    raw = json.loads((root / REGISTER).read_text(encoding="utf-8"))
    return Register(guards=raw["guards"], test_floor=int(raw["test_floor"]))


def count_tests(root: Path) -> int:
    """Every `test_` function defined under tests/, counted from the source."""
    total = 0
    for path in sorted((root / TESTS).rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        total += sum(
            1
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("test_")
        )
    return total


def problems(root: Path) -> list[str]:
    """Every way the suite has shrunk or lost a guard, in words an operator can act on."""
    register = load(root)
    found: list[str] = []
    for relative, names in register.guards.items():
        path = root / relative
        if not path.exists():
            found.append(f"{relative}: the guard file is gone")
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        defined = {
            node.name
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        found.extend(f"{relative}: {name} is gone" for name in names if name not in defined)
    counted = count_tests(root)
    if counted < register.test_floor:
        found.append(f"tests: {counted} test functions, below the floor of {register.test_floor}")
    return found
