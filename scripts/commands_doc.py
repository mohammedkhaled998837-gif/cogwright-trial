"""Write or check the command reference, straight from the parser.

The reference in `docs/commands.md` is generated from the command tree rather than typed,
so a command that exists is documented and a command that is documented exists. The check
mode is what the test suite runs: it fails when the file and the parser disagree, which is
the gap that let a documented command be missing from the parser.

Usage:

    python scripts/commands_doc.py --write
    python scripts/commands_doc.py --check
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import click

from cogwright.cli.main import cli

DOC = Path("docs/commands.md")
HEADER = """# Command reference

Generated from the command tree by `scripts/commands_doc.py`; do not edit by hand. Every
line here is a command the parser accepts, and `tests/test_cli_surface.py` fails if this
file and the parser ever disagree.

| Command | What it does |
| --- | --- |
"""


def leaves(command: click.Command, prefix: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    """Every runnable command path, with the first line of its help."""
    if isinstance(command, click.Group):
        found: list[tuple[str, str]] = []
        for name in command.list_commands(None):
            child = command.get_command(None, name)
            if child is not None:
                found.extend(leaves(child, (*prefix, name)))
        return found
    summary = (command.get_short_help_str(limit=120) or "").strip().replace("|", "/")
    return [(" ".join(prefix), summary)]


def render() -> str:
    rows = [f"| `cogwright {path}` | {summary} |" for path, summary in sorted(leaves(cli))]
    return HEADER + "\n".join(rows) + "\n"


def main(argv: list[str] | None = None, root: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write or check the command reference.")
    parser.add_argument("--write", action="store_true", help="write docs/commands.md")
    parser.add_argument("--check", action="store_true", help="fail when it is out of date")
    arguments = parser.parse_args(argv)
    where = Path.cwd() if root is None else root
    target = where / DOC
    text = render()

    if arguments.write:
        target.write_text(text, encoding="utf-8")
        print(f"wrote {DOC} with {len(leaves(cli))} commands")
        return 0
    if not target.exists():
        print(f"missing: {DOC}")
        return 1
    if target.read_text(encoding="utf-8") != text:
        print(f"stale: {DOC} does not match the command tree; run --write")
        return 1
    print(f"ok: {DOC} matches the command tree ({len(leaves(cli))} commands)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
