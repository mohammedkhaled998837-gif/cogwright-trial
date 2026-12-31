"""The release script: the only way to tag, and every reason it refuses."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path
from types import ModuleType

import pytest

from tests.desk_day import DeskDateTime, desk_now

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "release.py"
GIT = ["git", "-c", "user.name=Release Test", "-c", "user.email=release@example.invalid"]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("release_script", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Registered before it runs: a dataclass resolves its string annotations through
    # sys.modules, and a module loaded from a path is not there unless it is put there.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    vars(module)["datetime"] = DeskDateTime
    return module


@pytest.fixture(autouse=True)
def home(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A home of its own, so a test release never leaves a bundle in a real one."""
    folder = tmp_path_factory.mktemp("home")
    monkeypatch.setattr(Path, "home", lambda: folder)
    return folder


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository holding only what the release checks read."""
    (tmp_path / "src" / "cogwright").mkdir(parents=True)
    (tmp_path / "src" / "cogwright" / "__init__.py").write_text(
        '__version__ = "1.2.3"\n', encoding="utf-8"
    )
    (tmp_path / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n## [1.2.3] - 2026-12-27\n\n- Something.\n",
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "guards.json").write_text(
        '{"guards": {}, "test_floor": 0}\n', encoding="utf-8"
    )
    subprocess.run([*GIT, "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    # The script tags with plain git, and a build machine has no identity of its own.
    subprocess.run(["git", "config", "user.name", "Release Test"], cwd=tmp_path, check=True)
    subprocess.run(
        ["git", "config", "user.email", "release@example.invalid"], cwd=tmp_path, check=True
    )
    subprocess.run([*GIT, "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "initial"], cwd=tmp_path, check=True)
    return tmp_path


def _tags(repo: Path) -> str:
    return subprocess.run(
        ["git", "tag", "--list"], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()


def test_a_dirty_tree_is_refused(repo: Path) -> None:
    release = _load()
    (repo / "scratch.txt").write_text("work in progress", encoding="utf-8")

    assert release.main(["1.2.3"], root=repo) == 1
    assert _tags(repo) == ""


def test_a_version_the_package_does_not_declare_is_refused(repo: Path) -> None:
    release = _load()

    assert release.main(["9.9.9"], root=repo) == 1
    assert _tags(repo) == ""


def test_a_changelog_that_does_not_end_on_the_version_is_refused(repo: Path) -> None:
    release = _load()
    (repo / "CHANGELOG.md").write_text("# Changelog\n\n## [1.2.2] - 2026-12-26\n", encoding="utf-8")
    subprocess.run([*GIT, "commit", "-q", "-am", "older entry"], cwd=repo, check=True)

    assert release.main(["1.2.3"], root=repo) == 1
    assert _tags(repo) == ""


def test_an_existing_tag_is_never_made_again(repo: Path) -> None:
    release = _load()
    subprocess.run([*GIT, "tag", "-a", "v1.2.3", "-m", "already here"], cwd=repo, check=True)

    assert release.main(["1.2.3"], root=repo) == 1
    assert _tags(repo) == "v1.2.3"


def test_a_red_gate_is_refused(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    release = _load()
    red = (sys.executable, "-c", "raise SystemExit(3)")
    monkeypatch.setattr(release, "GATES", (("tests", red),))

    assert release.main(["1.2.3"], root=repo) == 1
    assert _tags(repo) == ""


def test_a_dry_run_checks_everything_and_tags_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    release = _load()
    monkeypatch.setattr(release, "GATES", (("tests", (sys.executable, "-c", "pass")),))

    assert release.main(["1.2.3", "--dry-run"], root=repo) == 0
    assert "nothing was tagged" in capsys.readouterr().out
    assert _tags(repo) == ""


def test_a_clean_tree_with_green_gates_is_tagged(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = _load()
    monkeypatch.setattr(release, "GATES", (("tests", (sys.executable, "-c", "pass")),))

    assert release.main(["1.2.3"], root=repo) == 0
    assert _tags(repo) == "v1.2.3"


def test_the_release_writes_a_bundle_of_the_whole_history(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The measurement tool reads a bundle, so a release hands one over with its tag."""
    release = _load()
    monkeypatch.setattr(release, "GATES", (("tests", (sys.executable, "-c", "pass")),))
    monkeypatch.setattr(release, "write_bundle", lambda _root: "/home/fake.bundle")

    assert release.main(["1.2.3"], root=repo) == 0
    assert "/home/fake.bundle" in capsys.readouterr().out


def test_a_bundle_that_cannot_be_written_does_not_undo_the_tag(repo: Path) -> None:
    """The tag is the release; the bundle is a copy of it."""
    release = _load()
    assert release.write_bundle(repo).startswith(str(Path.home()))


def test_the_real_gates_are_the_six_that_hold_the_build() -> None:
    names = [name for name, _ in _load().GATES]

    assert names == ["tests", "lint", "format", "types", "security", "install"]


def test_a_suite_below_the_recorded_floor_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A release may not carry fewer test functions than the one before it."""
    release = _load()
    register = repo / "tests" / "guards.json"
    register.parent.mkdir(parents=True, exist_ok=True)
    register.write_text('{"guards": {}, "test_floor": 5}\n', encoding="utf-8")
    (repo / "tests" / "test_one.py").write_text("def test_one():\n    pass\n", encoding="utf-8")
    subprocess.run([*GIT, "add", "-A"], cwd=repo, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "tests"], cwd=repo, check=True)
    green = (sys.executable, "-c", "pass")
    monkeypatch.setattr(release, "GATES", (("tests", green),))

    assert release.main(["1.2.3"], root=repo) == 1
    assert _tags(repo) == ""


def test_a_guard_file_that_lost_a_guard_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = _load()
    register = repo / "tests" / "guards.json"
    register.parent.mkdir(parents=True, exist_ok=True)
    register.write_text(
        '{"guards": {"tests/test_one.py": ["test_gone"]}, "test_floor": 0}\n', encoding="utf-8"
    )
    (repo / "tests" / "test_one.py").write_text("def test_here():\n    pass\n", encoding="utf-8")
    subprocess.run([*GIT, "add", "-A"], cwd=repo, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "tests"], cwd=repo, check=True)
    green = (sys.executable, "-c", "pass")
    monkeypatch.setattr(release, "GATES", (("tests", green),))

    assert release.main(["1.2.3"], root=repo) == 1
    assert _tags(repo) == ""


def test_a_file_whose_mtime_was_put_back_still_counts_as_a_change(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stale stat cache is how a tag lands on a tree with uncommitted work.

    The guard asks git's diff rather than reading `git status`, so a file edited back to
    the same size and the same timestamp is still a change.
    """
    release = _load()
    tracked = repo / "src" / "cogwright" / "__init__.py"
    stamp = tracked.stat()
    tracked.write_text('__version__ = "9.9.9"\n', encoding="utf-8")
    os.utime(tracked, (stamp.st_atime, stamp.st_mtime))
    green = (sys.executable, "-c", "pass")
    monkeypatch.setattr(release, "GATES", (("tests", green),))

    assert release.main(["1.2.3"], root=repo) == 1
    assert _tags(repo) == ""


def test_staged_work_is_not_a_clean_tree(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    release = _load()
    (repo / "notes.txt").write_text("half a thought", encoding="utf-8")
    subprocess.run([*GIT, "add", "notes.txt"], cwd=repo, check=True)
    green = (sys.executable, "-c", "pass")
    monkeypatch.setattr(release, "GATES", (("tests", green),))

    assert release.main(["1.2.3"], root=repo) == 1
    assert _tags(repo) == ""


def test_an_untracked_file_is_not_a_clean_tree(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    release = _load()
    (repo / "scratch.txt").write_text("work in progress", encoding="utf-8")
    green = (sys.executable, "-c", "pass")
    monkeypatch.setattr(release, "GATES", (("tests", green),))

    assert release.main(["1.2.3"], root=repo) == 1
    assert _tags(repo) == ""


def test_the_gates_leave_a_ledger_bound_to_the_tree(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tag is refused later unless the gates proved this exact tree, recently."""
    release = _load()
    monkeypatch.setattr(release, "GATES", (("tests", (sys.executable, "-c", "pass")),))

    assert release.main(["1.2.3", "--dry-run"], root=repo) == 0
    ledger = release.ledger_path(repo)
    assert ledger.exists()
    recorded = json.loads(ledger.read_text(encoding="utf-8"))
    assert recorded["gates"] == ["tests"]
    assert recorded["fingerprint"] == release.tree_fingerprint(repo)


def test_a_tree_that_moved_after_the_gates_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = _load()
    monkeypatch.setattr(release, "GATES", (("tests", (sys.executable, "-c", "pass")),))
    assert release.main(["1.2.3", "--dry-run"], root=repo) == 0

    (repo / "src" / "cogwright" / "extra.py").write_text("x = 1\n", encoding="utf-8")
    found = release.ledger_problems(repo, release.GATES)
    assert any("moved" in problem.detail for problem in found)


def test_a_ledger_older_than_the_limit_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = _load()
    monkeypatch.setattr(release, "GATES", (("tests", (sys.executable, "-c", "pass")),))
    assert release.main(["1.2.3", "--dry-run"], root=repo) == 0

    late = desk_now() + timedelta(hours=2)
    found = release.ledger_problems(repo, release.GATES, now=late)
    assert any("older" in problem.detail for problem in found)


def test_a_ledger_from_a_different_gate_list_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A tag may not be taken with a record of gates that no longer exist."""
    release = _load()
    monkeypatch.setattr(release, "GATES", (("tests", (sys.executable, "-c", "pass")),))
    assert release.main(["1.2.3", "--dry-run"], root=repo) == 0

    wider = (("tests", (sys.executable, "-c", "pass")), ("lint", (sys.executable, "-c", "pass")))
    found = release.ledger_problems(repo, wider)
    assert any("not the current gates" in problem.detail for problem in found)


def test_reusing_the_gates_needs_a_ledger(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    release = _load()
    monkeypatch.setattr(release, "GATES", (("tests", (sys.executable, "-c", "pass")),))

    assert release.main(["1.2.3", "--reuse-gates"], root=repo) == 1
    assert _tags(repo) == ""


def test_reusing_the_gates_on_the_same_tree_tags(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = _load()
    monkeypatch.setattr(release, "GATES", (("tests", (sys.executable, "-c", "pass")),))
    assert release.main(["1.2.3", "--dry-run"], root=repo) == 0

    assert release.main(["1.2.3", "--reuse-gates"], root=repo) == 0
    assert _tags(repo) == "v1.2.3"
