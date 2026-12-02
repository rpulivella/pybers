# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every command prints through the shared components, never styling text itself.

A command module that builds Rich text or names a style would print a part its own
way, so the layout, the spacing and the color of everything shown would drift apart,
and a component naming a style the theme lacks would escape the theme's one change.
"""

import ast
from pathlib import Path

import pytest

from pybers.cli._console import themeStyles

cliPath: Path = Path(__file__).parent.parent / "src" / "pybers" / "cli"
# The modules that are the components, and the theme and logo they draw with.
componentModules: frozenset[str] = frozenset({
    "_report.py", "_help.py", "_console.py", "_logo.py",
})
commandModules: list[Path] = sorted(
    path for path in cliPath.glob("*.py") if path.name not in componentModules
)


def listStyling(path: Path) -> list[str]:
    """Return each place a module builds Rich text or passes a style, by line."""
    found = []
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Call):
            called = node.func
            name = called.id if isinstance(called, ast.Name) else (
                called.attr if isinstance(called, ast.Attribute) else ""
            )
            if name in {"Text", "assemble"}:
                found.append(f"{path.name}:{node.lineno} builds {name}")
            # A theme style is passed as its name, where a border style is a value.
            found += [
                f"{path.name}:{node.lineno} passes {each.arg}"
                for each in node.keywords
                if each.arg and "style" in each.arg
                and isinstance(each.value, ast.Constant)
                and isinstance(each.value.value, str)
            ]
    return found


@pytest.mark.parametrize("path", commandModules, ids=lambda path: path.name)
def testCommandPrintsOnlyThroughComponents(path: Path) -> None:
    assert listStyling(path) == []


def listStylesNamed(path: Path) -> list[tuple[int, str]]:
    """Return each style a module names as text, with its line."""
    found = []
    for node in ast.walk(ast.parse(path.read_text())):
        if not isinstance(node, ast.Call):
            continue
        called = node.func
        name = called.id if isinstance(called, ast.Name) else (
            called.attr if isinstance(called, ast.Attribute) else ""
        )
        candidates = [
            each.value for each in node.keywords if "style" in (each.arg or "")
        ]
        if name in {"Text", "append"} and len(node.args) > 1:
            candidates.append(node.args[1])
        if name == "assemble":
            candidates += [
                each.elts[1] for each in node.args
                if isinstance(each, ast.Tuple) and len(each.elts) == 2
            ]
        found += [
            (node.lineno, each.value) for each in candidates
            if isinstance(each, ast.Constant) and isinstance(each.value, str)
        ]
    return found


@pytest.mark.parametrize("name", sorted(componentModules))
def testComponentsDrawOnlyThroughTheThemesStyles(name: str) -> None:
    named = listStylesNamed(cliPath / name)
    assert [each for each in named if each[1] not in themeStyles] == []
