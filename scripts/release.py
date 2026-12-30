"""Tag a release, after proving the tree deserves one.

A tag is the one thing in this repository that cannot be taken back, so it is not made
by hand. This script is the only route to one, and it refuses on every condition that has
put a tag on a red tree before:

1. the working tree is not clean;
2. the package version, or the newest entry in the changelog, is not the version asked for;
3. the tag already exists - tags are never moved and never remade;
4. any gate is red: the full test suite at the coverage floor, lint, format, types, the
   security rules, and a fresh install into an empty virtual environment.

Only local gates live here. The gates that need the network or a container engine (the
dependency audit, the wheel build and smoke test, the image build) are CI-only: they block
the push, not the tag, and CONTRIBUTING says which is which.

``--dry-run`` runs every check and stops before the tag, which is what a release
candidate check should be.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType

VERSION_FILE = Path("src/cogwright/__init__.py")
CHANGELOG = Path("CHANGELOG.md")

#: The gates, in the order they run. A gate is (name, command); every one must pass.
GATES: tuple[tuple[str, tuple[str, ...]], ...] = (
    # The coverage floor is the same number the workflow enforces, so a tree that
    # would fail CI on coverage cannot be tagged here.
    (
        "tests",
        (
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--cov",
            "--cov-config=pyproject.toml",
            "--cov-fail-under=97",
        ),
    ),
    ("lint", (sys.executable, "-m", "ruff", "check", ".")),
    ("format", (sys.executable, "-m", "ruff", "format", "--check", ".")),
    ("types", (sys.executable, "-m", "mypy")),
    ("security", (sys.executable, "-m", "ruff", "check", "--select", "S", "src")),
    # The one gate that needs the network: it installs the package into an empty
    # virtual environment and runs the suite there, which is what a user gets.
    ("install", (sys.executable, "scripts/fresh_install.py")),
)

_VERSION = re.compile(r'^__version__ = "([^"]+)"$', re.MULTILINE)
_HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+)\]", re.MULTILINE)


@dataclass(frozen=True)
class Problem:
    """A reason the tree cannot be tagged, in the words the operator needs."""

    check: str
    detail: str


def _git(root: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments], cwd=root, capture_output=True, text=True, check=False
    )
    return result.stdout.strip()


def read_version(root: Path) -> str | None:
    """The version the package declares, or None when the file does not say."""
    text = (root / VERSION_FILE).read_text(encoding="utf-8")
    found = _VERSION.search(text)
    return None if found is None else found.group(1)


def newest_changelog_version(root: Path) -> str | None:
    """The newest released version in the changelog, ignoring the unreleased section."""
    found = _HEADING.search((root / CHANGELOG).read_text(encoding="utf-8"))
    return None if found is None else found.group(1)


def tree_problems(root: Path) -> list[str]:
    """Why the tree is not clean, asked of git's own diff rather than of its prose.

    `git status` renders a paragraph and can be talked into saying "clean" by a stale stat
    cache; `update-index --refresh` first, then `diff --quiet` and `diff --cached --quiet`,
    answers the question directly and exits non-zero when there is anything to answer for.
    Untracked files count as work too, so they are checked separately.
    """

    # Its exit status reports files whose stat information needed refreshing, which is the
    # situation this is here to survive, so the result is deliberately not inspected.
    def _git_code(*arguments: str) -> int:
        return subprocess.run(
            ["git", *arguments], cwd=root, capture_output=True, check=False
        ).returncode

    _git_code("update-index", "--refresh")
    found: list[str] = []
    if _git_code("diff", "--quiet"):
        found.append("the working tree has changes that are not committed")
    if _git_code("diff", "--cached", "--quiet"):
        found.append("the index has staged changes")
    if _git(root, "ls-files", "--others", "--exclude-standard"):
        found.append("the tree has untracked files")
    return found


def tag_exists(root: Path, version: str) -> bool:
    return bool(_git(root, "rev-parse", "-q", "--verify", f"refs/tags/v{version}"))


def _guards_module() -> ModuleType:
    """The guard register, loaded from beside this script."""
    spec = importlib.util.spec_from_file_location(
        "guards_script", Path(__file__).resolve().parent / "guards.py"
    )
    if spec is None or spec.loader is None:  # pragma: no cover - the file is in the repo
        raise RuntimeError("the guard register module could not be loaded")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def problems(root: Path, version: str) -> list[Problem]:
    """Every reason not to tag, before anything expensive runs."""
    found: list[Problem] = []
    found.extend(Problem("tree", detail) for detail in tree_problems(root))
    declared = read_version(root)
    if declared != version:
        found.append(Problem("version", f"{VERSION_FILE} says {declared}, not {version}"))
    newest = newest_changelog_version(root)
    if newest != version:
        found.append(Problem("changelog", f"the newest entry is {newest}, not {version}"))
    if tag_exists(root, version):
        found.append(Problem("tag", f"v{version} already exists; tags are never moved"))
    # A release may not carry a smaller suite or a guard file that lost a guard.
    found.extend(Problem("guards", detail) for detail in _guards_module().problems(root))
    return found


def gate_failures(root: Path, gates: tuple[tuple[str, tuple[str, ...]], ...]) -> list[Problem]:
    """The gates that did not pass, with the last line they printed."""
    found: list[Problem] = []
    for name, command in gates:
        result = subprocess.run(command, cwd=root, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            tail = (result.stdout + result.stderr).strip().splitlines()
            found.append(Problem(name, tail[-1] if tail else f"exit {result.returncode}"))
    return found


#: How long a gate ledger stays usable. A run that takes longer than this has been abandoned
#: somewhere, and the tree it proved is not the tree in front of us any more.
LEDGER_TTL = timedelta(minutes=30)


def ledger_path(root: Path) -> Path:
    """The ledger lives inside the repository's own git directory, so it never gets committed."""
    git_dir = _git(root, "rev-parse", "--absolute-git-dir").strip()
    return Path(git_dir) / "cogwright-gates.json"


def tree_fingerprint(root: Path) -> str:
    """HEAD plus every change in it: the identity of the tree the gates actually proved."""
    head = _git(root, "rev-parse", "HEAD").strip()
    dirty = subprocess.run(
        ["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, check=False
    ).stdout
    return f"{head}:{len(dirty.splitlines())}:{hash(dirty) & 0xFFFFFFFF:x}"


def write_ledger(root: Path, gates: tuple[tuple[str, tuple[str, ...]], ...]) -> Path:
    """Record which gates ran, on which tree, and when - so a tag can be refused later."""
    path = ledger_path(root)
    path.write_text(
        json.dumps(
            {
                "fingerprint": tree_fingerprint(root),
                "recorded_at": datetime.now(timezone.utc).isoformat(),
                "gates": [name for name, _ in gates],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def ledger_problems(
    root: Path,
    gates: tuple[tuple[str, tuple[str, ...]], ...],
    *,
    now: datetime | None = None,
) -> list[Problem]:
    """Every reason the recorded gate run cannot stand behind this tag."""
    path = ledger_path(root)
    if not path.exists():
        return [Problem("gates", f"no gate ledger at {path}; run the gates first")]
    try:
        ledger = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as failure:
        return [Problem("gates", f"the ledger is unreadable: {failure}")]
    found: list[Problem] = []
    if ledger.get("fingerprint") != tree_fingerprint(root):
        found.append(Problem("gates", "the tree moved after the gates ran"))
    recorded = ledger.get("gates")
    if recorded != [name for name, _ in gates]:
        found.append(Problem("gates", f"the ledger records {recorded}, not the current gates"))
    moment = datetime.now(timezone.utc) if now is None else now
    try:
        recorded_at = datetime.fromisoformat(str(ledger.get("recorded_at")))
    except ValueError:
        return [Problem("gates", "the ledger has no readable timestamp")]
    if moment - recorded_at > LEDGER_TTL:
        found.append(Problem("gates", f"the gate ledger is older than {LEDGER_TTL}"))
    return found


def write_bundle(root: Path) -> str:
    """Write the whole history to one file, which is what the release measurement reads.

    A bundle is the repository and every ref in it, so a reader gets the tags and the full
    history without a clone. A bundle that cannot be written does not undo the tag: the tag
    is the release, and the bundle is the copy handed over afterwards.
    """
    target = Path.home() / f"{root.resolve().name}.bundle"
    result = subprocess.run(
        ["git", "bundle", "create", str(target), "--all"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return f"not written: {(result.stderr.strip().splitlines() or ['unknown'])[-1]}"
    return str(target)


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tag a release, after proving it deserves one.")
    parser.add_argument("version", help="the version to tag, without the leading v")
    parser.add_argument(
        "--dry-run", action="store_true", help="run every check and stop before the tag"
    )
    parser.add_argument(
        "--reuse-gates",
        action="store_true",
        help="tag with the gates a previous run recorded, if the tree has not moved",
    )
    arguments = parser.parse_args(argv)
    where = Path.cwd() if root is None else root

    refused = problems(where, arguments.version)
    for problem in refused:
        print(f"refused: {problem.check}: {problem.detail}")
    if refused:
        return 1

    if arguments.reuse_gates:
        reused = ledger_problems(where, GATES)
        for problem in reused:
            print(f"refused: {problem.check}: {problem.detail}")
        if reused:
            return 1
        print("gates: reused the recorded run; the tree has not moved")
    else:
        for name, _ in GATES:
            print(f"gate: {name} ...")
        failed = gate_failures(where, GATES)
        for problem in failed:
            print(f"refused: {problem.check}: {problem.detail}")
        if failed:
            return 1
        print(f"gates: recorded at {write_ledger(where, GATES)}")

    if arguments.dry_run:
        print(f"dry run: v{arguments.version} would be tagged; nothing was tagged")
        return 0

    _git(where, "tag", "-a", f"v{arguments.version}", "-m", f"{arguments.version}: release")
    print(f"tagged v{arguments.version} at {_git(where, 'rev-parse', '--short', 'HEAD')}")
    print(f"bundle: {write_bundle(where)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
