# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Every value of a JSON form, made wrong one at a time, is rejected or kept exactly.

The form is walked rather than listed, so a field added later is covered with no test
of its own. A form is rejected with a `PybersError`, or saves and reads back the same.
"""

import json
from collections.abc import Iterator, Sequence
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


def buildChangedForm(text: str, places: Sequence[TreePath], wrong: object) -> str:
    """Return a form with one value set at each of the places given."""
    tree: Any = json.loads(text)
    for place in places:
        holder = tree
        for key in place[:-1]:
            holder = holder[key]
        holder[place[-1]] = wrong
    return json.dumps(tree)


def isRejectedOnReading(text: str) -> bool:
    """Report whether a form is rejected before there is a document to save."""
    try:
        pybers.parseJsonForm(text)
    except pybers.PybersError:
        return True
    return False


def listHoles(
    text: str, places: Sequence[TreePath], wrong: object, settled: set[str], path: Path
) -> dict[str, str]:
    """Return each place where a value was neither rejected nor kept, and how.

    Every place is changed at once, since a form kept exactly keeps each of them, and a
    group that is not is halved until one place answers alone.
    """
    if not places:
        return {}
    hole: str | None = None
    try:
        document = pybers.parseJsonForm(buildChangedForm(text, places, wrong))
        assert isinstance(document, pybers.Document)
        document.save(path)
        changed = listDifferences(
            pybers.formatJsonForm(pybers.open(path)), pybers.formatJsonForm(document)
        ) - settled
        kept = {each for each in changed if not each.endswith(renumbered)}
        if not kept:
            return {}
        hole = f"reads back with another {', '.join(sorted(kept))}"
    except pybers.PybersError:
        pass
    except Exception as exc:
        hole = f"raises {type(exc).__name__}: {exc}"
    if len(places) == 1:
        return {} if hole is None else {formatPlace(places[0]): hole}
    middle = len(places) // 2
    return listHoles(text, places[:middle], wrong, settled, path) | (
        listHoles(text, places[middle:], wrong, settled, path)
    )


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
    tried: set[str] = set()
    reaching: list[TreePath] = []
    for place, value in iterateLeaves(json.loads(text)["document"], ("document",)):
        name = formatPlace(place)
        # An omitted property takes its default, which is what null asks for.
        if name in tried or wrong is None and "drawableStyle" in name:
            continue
        tried.add(name)
        if (type(value) is not type(wrong) or value != wrong) and (
            not isRejectedOnReading(buildChangedForm(text, [place], wrong))
        ):
            reaching.append(place)
    assert listHoles(text, reaching, wrong, settled, path) == {}
    assert len(tried) > 300
