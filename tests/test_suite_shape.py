"""Guards against a test file losing its guards, or the suite quietly shrinking.

A test file that is replaced instead of extended keeps the build green while the guard it
held disappears - that happened once and no gate could see it. `tests/guards.json` names
the guards and the floor on the number of test functions; this file enforces both, and the
release script refuses to tag when either is broken.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]


def _guards() -> ModuleType:
    spec = importlib.util.spec_from_file_location("guards_script", ROOT / "scripts" / "guards.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_named_guards_are_still_in_their_files() -> None:
    assert _guards().problems(ROOT) == []


def test_the_register_names_every_guard_file() -> None:
    register = _guards().load(ROOT)

    assert "tests/test_docs_examples.py" in register.guards
    assert "tests/test_cli_surface.py" in register.guards
    assert register.test_floor > 0
