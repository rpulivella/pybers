# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every value of a JSON form, made wrong one at a time, is rejected or kept exactly.

The form is walked rather than listed, so a field added later is covered with no test
of its own. A form is rejected with a `PybersError`, or saves and reads back the same.
"""

import json
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import pybers

# A place in a form's tree, each list's position kept so a value can be set there.
type TreePath = tuple[str | int, ...]

wrongValues: tuple[object, ...] = (
    -5, 0, 1, 10**6, 1.5, "", "zz", "A1", True, None, [], {}
)
# What reads back another way on purpose, since a drawable's place is counted anew.
renumbered: str = "drawableStyle.zIndex"


def buildFormText() -> str:
    """Return the form of a created document holding one of each part."""
    document = pybers.create("en_US")
    sheet = document.sheet()
    table = sheet.tableAdd("Costs", 5, 4)
    table.headersSet(headerRows=1, footerRows=1)
    table.cell("A1").value = "Item"
    table.cell("B2").value = Decimal("1.5")
    table.cell("B3").formulaSet("=SUM(B2:B2)")
    table.mergeAdd("C2:D2")
    document.cellStyleUpdate("Sheet 1::Costs::B2", pybers.CellStyle(padding=6))
    document.cellBordersSet(
        "Sheet 1::Costs::B2", pybers.CellBorderPosition.OUTER, width=2
    )
    document.trackStyleUpdate(
        "Sheet 1::Costs::3", pybers.TrackStyle(pybers.TrackVisibility.COLLAPSE)
    )
    document.drawableStyleUpdate(
        "Sheet 1::Costs", pybers.DrawableStyle(width=Decimal(400))
    )
    document.sheetAdd("Notes").tableAdd("Other", 2, 2).cell("A1").value = "note"
    sheet.textBoxAdd(
        "Lorem ipsum", pybers.DrawableStyle(left=Decimal(10), top=Decimal(300))
    )
    document.drawableStyleUpdate(
        "Sheet 1::@text-box", pybers.parseDrawableStyle("border: 2pt solid #ff0000ff")
    )
    return pybers.formatJsonForm(document)


def iterateLeaves(tree: Any, path: TreePath = ()) -> Iterator[tuple[TreePath, object]]:
    """Yield each value of a tree with its place, an empty list or object as a value."""
    children: list[tuple[str | int, Any]] = (
        list(tree.items()) if isinstance(tree, dict)
        else list(enumerate(tree)) if isinstance(tree, list) else []
    )
    if not children:
        yield path, str(tree) if isinstance(tree, dict | list) else tree
    for key, child in children:
        yield from iterateLeaves(child, (*path, key))


def formatPlace(path: TreePath) -> str:
    """Return a place without its positions, so each kind of value is tried once."""
    return ".".join("#" if isinstance(each, int) else each for each in path)


def listDifferences(first: str, second: str) -> set[str]:
    """Return each place whose value differs between two forms."""
    before = dict(iterateLeaves(json.loads(first)))
    after = dict(iterateLeaves(json.loads(second)))
    return {
        formatPlace(each) for each in before.keys() | after.keys()
        if before.get(each, "absent") != after.get(each, "absent")
    }


def findHole(text: str, settled: set[str], path: Path) -> str | None:
    """Return how a form was neither rejected nor kept, or None when it was either."""
    try:
        document = pybers.parseJsonForm(text)
        assert isinstance(document, pybers.Document)
        document.save(path)
    except pybers.PybersError:
        return None
    except Exception as exc:
        return f"raises {type(exc).__name__}: {exc}"
    changed = listDifferences(
        pybers.formatJsonForm(pybers.open(path)), pybers.formatJsonForm(document)
    ) - settled
    kept = {each for each in changed if not each.endswith(renumbered)}
    return f"reads back with another {', '.join(sorted(kept))}" if kept else None


@pytest.mark.parametrize("wrong", wrongValues, ids=repr)
def testAWrongValueAnywhereIsRejectedOrKept(wrong: object, tmp_path: Path) -> None:
    text = buildFormText()
    path = tmp_path / "form.numbers"
    valid = pybers.parseJsonForm(text)
    assert isinstance(valid, pybers.Document)
    valid.save(path)
    # What a first save settles in any form, such as the format Numbers would pick.
    settled = listDifferences(
        pybers.formatJsonForm(pybers.open(path)), pybers.formatJsonForm(valid)
    )
    holes: dict[str, str] = {}
    tried: set[str] = set()
    for place, value in iterateLeaves(json.loads(text)["document"], ("document",)):
        name = formatPlace(place)
        # An unstated property takes its default, which is what null asks for.
        if name in tried or wrong is None and "drawableStyle" in name:
            continue
        tried.add(name)
        if type(value) is type(wrong) and value == wrong:
            continue
        tree: Any = json.loads(text)
        holder = tree
        for key in place[:-1]:
            holder = holder[key]
        holder[place[-1]] = wrong
        hole = findHole(json.dumps(tree), settled, path)
        if hole is not None:
            holes[name] = hole
    assert holes == {}
    assert len(tried) > 300
