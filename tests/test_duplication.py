"""The duplication report, and the fact that it is a report and not a gate."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "duplication.py"


def _run(target: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_a_planted_copy_is_reported_even_when_every_name_changed(tmp_path: Path) -> None:
    body = """\
def {name}(rows):
    total = 0
    for row in rows:
        if row:
            total += row
        else:
            total -= {step}
    return total
"""
    module = tmp_path / "sample.py"
    module.write_text(body.format(name="first", step=1) + "\n" + body.format(name="second", step=1))

    result = _run(tmp_path)

    assert "duplication: pairs = 1 (limit 0, over)" in result.stdout
    assert "first" in result.stdout and "second" in result.stdout
    # Over the threshold is a red number, and a red number is what the exit status says.
    assert result.returncode == 1


def test_a_body_that_differs_by_one_line_is_a_near_duplicate(tmp_path: Path) -> None:
    body = """\
def {name}(rows):
    total = 0
    for row in rows:
        if row:
            total += row
        else:
            total -= 1
    {extra}
    return total
"""
    module = tmp_path / "sample.py"
    module.write_text(
        body.format(name="first", extra="pass")
        + "\n"
        + body.format(name="second", extra="total *= 2")
    )

    result = _run(tmp_path)

    assert "duplication: pairs = 0" in result.stdout
    assert "duplication: near_dup = 1" in result.stdout


def test_short_functions_are_filtered_rather_than_compared(tmp_path: Path) -> None:
    module = tmp_path / "sample.py"
    module.write_text("def a(x):\n    return x\n\n\ndef b(x):\n    return x\n")

    result = _run(tmp_path)

    assert "duplication: 0 blocks compared, 2 filtered below 12 nodes" in result.stdout
    assert result.returncode == 0
