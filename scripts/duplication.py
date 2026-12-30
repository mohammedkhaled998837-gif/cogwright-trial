"""Report duplicated code, so the number is visible without ever failing the build.

The build must not stay red on a number everyone already knows is red, and the number
must not be allowed to disappear either. So this script always prints every figure it
computes and only exits non-zero when a threshold is crossed; CI runs it with
``continue-on-error: true`` and the figures are copied into the changelog.

The measurement, in the order the report prints it:

``blocks``    every function and method with a body long enough to be worth comparing;
``filtered``  blocks too short to be a duplicate worth fixing (one-line wrappers, props);
``pairs``     pairs of blocks whose bodies are identical once every name is erased, so a
              renamed copy still counts;
``near-dup``  pairs that are not identical but are at least ``NEAR_RATIO`` similar;
``command-shape``  pairs whose bodies are the same sequence of statement kinds - the shape
              a copy-paste leaves behind when the names and the constants both changed.

Thresholds live here and nowhere else. Raising one to get a green build is the one thing
this script exists to prevent.
"""

from __future__ import annotations

import ast
import difflib
import sys
from dataclasses import dataclass
from pathlib import Path

#: A body smaller than this many syntax nodes is not compared: two accessors are not a defect.
FILTER_BELOW = 12
#: Similarity at which two different bodies are called near-duplicates.
NEAR_RATIO = 0.85
#: Shape pairs are only interesting when the shared shape is this big.
MIN_SHAPE_NODES = 8

#: The ceiling this project holds itself to. Exceeding it is reported, never hidden.
THRESHOLDS = {"pairs": 0, "near_dup": 0, "command_shape": 0}


@dataclass(frozen=True)
class Block:
    """One function body, reduced to what makes two of them the same code."""

    where: str
    nodes: int
    exact: str
    shape: str
    text: str


def _erased(node: ast.AST) -> str:
    """The node as text with every name and constant erased."""
    copy = ast.parse(ast.unparse(node))
    for child in ast.walk(copy):
        if isinstance(child, ast.Name):
            child.id = "_"
        elif isinstance(child, ast.Attribute):
            child.attr = "_"
        elif isinstance(child, ast.Constant):
            child.value = 0
        elif isinstance(child, ast.arg):
            child.arg = "_"
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            child.name = "_"
    return ast.dump(copy)


def _shape(node: ast.AST) -> str:
    return "".join(type(child).__name__ for child in ast.walk(node))


def blocks_in(path: Path) -> tuple[list[Block], int]:
    """Every comparable block in one file, and how many were filtered out."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[Block] = []
    filtered = 0
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        nodes = sum(1 for _ in ast.walk(ast.Module(body=node.body, type_ignores=[])))
        where = f"{path}:{node.lineno}:{node.name}"
        if nodes < FILTER_BELOW:
            filtered += 1
            continue
        found.append(
            Block(
                where=where,
                nodes=nodes,
                exact=_erased(ast.Module(body=node.body, type_ignores=[])),
                shape=_shape(ast.Module(body=node.body, type_ignores=[])),
                text=ast.unparse(ast.Module(body=node.body, type_ignores=[])),
            )
        )
    return found, filtered


def collect(root: Path) -> tuple[list[Block], int]:
    blocks: list[Block] = []
    filtered = 0
    for path in sorted(root.rglob("*.py")):
        found, skipped = blocks_in(path)
        blocks.extend(found)
        filtered += skipped
    return blocks, filtered


def report(blocks: list[Block]) -> dict[str, list[tuple[str, str]]]:
    """The pairs behind each figure, so a red number points at the code."""
    exact: dict[str, list[Block]] = {}
    shape: dict[str, list[Block]] = {}
    for block in blocks:
        exact.setdefault(block.exact, []).append(block)
        if len(block.shape) >= MIN_SHAPE_NODES:
            shape.setdefault(block.shape, []).append(block)

    pairs: list[tuple[str, str]] = []
    for group in exact.values():
        for index, first in enumerate(group):
            for second in group[index + 1 :]:
                pairs.append((first.where, second.where))

    near: list[tuple[str, str]] = []
    for index, first in enumerate(blocks):
        for second in blocks[index + 1 :]:
            if first.exact == second.exact:
                continue
            # A size difference alone rules a pair out, and checking it first keeps the
            # comparison count down on a tree this size.
            if abs(first.nodes - second.nodes) > max(2, first.nodes // 4):
                continue
            matcher = difflib.SequenceMatcher(None, first.text, second.text)
            if matcher.quick_ratio() < NEAR_RATIO:
                continue
            if matcher.ratio() >= NEAR_RATIO:
                near.append((first.where, second.where))

    shapes: list[tuple[str, str]] = []
    seen = {(min(a, b), max(a, b)) for a, b in pairs}
    for group in shape.values():
        for index, first in enumerate(group):
            for second in group[index + 1 :]:
                key = (min(first.where, second.where), max(first.where, second.where))
                if key in seen:
                    continue
                seen.add(key)
                shapes.append((first.where, second.where))

    return {"pairs": pairs, "near_dup": near, "command_shape": shapes}


def main(root: Path) -> int:
    blocks, filtered = collect(root)
    found = report(blocks)
    print(
        f"duplication: {len(blocks)} blocks compared, {filtered} filtered below "
        f"{FILTER_BELOW} nodes"
    )
    over = False
    for name, limit in THRESHOLDS.items():
        hits = found[name]
        state = "ok" if len(hits) <= limit else "over"
        over = over or len(hits) > limit
        print(f"duplication: {name} = {len(hits)} (limit {limit}, {state})")
        for first, second in hits[:20]:
            print(f"  {name}: {first}  <->  {second}")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "src")))
