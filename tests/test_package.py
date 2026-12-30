"""The package exposes exactly one version source, and it is a valid semver."""

from __future__ import annotations

import re
from pathlib import Path

from click.testing import CliRunner

import cogwright
from cogwright.cli.main import cli


def test_version_is_semver() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", cogwright.__version__)


def test_public_surface_is_declared() -> None:
    assert cogwright.__all__ == ["__version__"]


def test_the_version_is_the_newest_release_in_the_changelog() -> None:
    """`--version` and `doctor` quote a release that exists, not a number left behind."""
    changelog = (Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text()
    released = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", changelog, re.MULTILINE)
    assert released, "the changelog records no release"
    assert cogwright.__version__ == released[0]


def test_the_console_script_reports_the_package_version() -> None:
    runner = CliRunner()
    result = runner.invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert cogwright.__version__ in result.output
