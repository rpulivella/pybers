# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
When an edit fails: at once if never right, or on saving if a later edit may fix it.

`Document.validate` takes the path a save takes and stops before the file, so a long
session asks at any time what a save would say.
"""

from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath
from pybers import TrackStyle, TrackVisibility
from pybers.drawable.update import findComputedStyle, listComputedDrawables

hide: TrackStyle = TrackStyle(TrackVisibility.COLLAPSE)
bodyHidden: str = "cannot have every body row hidden"


def buildCosts() -> pybers.Document:
    """Return a created document whose table shows only its fourth row."""
    document = pybers.create("en_US")
    document.sheet().tableAdd("Costs", 4, 3).cell("A4").value = "Total"
    document.trackStyleUpdate("Sheet 1::Costs::1:3", hide)
    return document


def testAStateALaterEditPutsRightIsNoErrorUntilItIsSaved(tmp_path: Path) -> None:
    document = buildCosts()
    table = document.table()
    table.rowRemove(4)
    with pytest.raises(pybers.WriteError, match=bodyHidden):
        document.validate()
    with pytest.raises(pybers.WriteError, match=bodyHidden):
        document.save(tmp_path / "costs.numbers")
    assert not (tmp_path / "costs.numbers").exists()
    table.rowAdd(4)
    document.validate()
    document.save(tmp_path / "costs.numbers")
    assert pybers.open(tmp_path / "costs.numbers").table().rowCount == 4


def testAHeaderMadeOfTheLastVisibleRowIsJudgedOnSaving(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    table = document.sheet().tableAdd("Costs", 4, 3)
    document.trackStyleUpdate("Sheet 1::Costs::2:4", hide)
    table.headersSet(headerRows=1)
    with pytest.raises(pybers.WriteError, match=bodyHidden):
        document.save(tmp_path / "costs.numbers")


def testAFormHidingEveryRowIsJudgedOnSaving(tmp_path: Path) -> None:
    document = buildCosts()
    text = pybers.formatJsonForm(document).replace(
        '"trackStyles": {', '"trackStyles": {"4": {"visibility": "collapse"},'
    )
    rebuilt = pybers.parseJsonForm(text)
    assert isinstance(rebuilt, pybers.Document)
    with pytest.raises(pybers.WriteError, match=bodyHidden):
        rebuilt.save(tmp_path / "costs.numbers")


@pytest.mark.parametrize("stem", [
    "129h-filter-and-person-hide-a-row", "131b-pivot-tracks-hidden",
    "121f-drawables-grouped", "20-formula-shapes",
])
def testValidatingChangesNothing(stem: str, tmp_path: Path) -> None:
    path = findDocumentPath(stem)
    document = pybers.open(path)
    document.validate()
    document.validate()
    assert document == pybers.open(path)
    document.save(tmp_path / "validated.numbers")
    pybers.open(path).save(tmp_path / "plain.numbers")
    assert (tmp_path / "validated.numbers").read_bytes() == (
        tmp_path / "plain.numbers"
    ).read_bytes()


def listComputedStyles(document: pybers.Document) -> list[pybers.DrawableStyle]:
    """Return where each table and drawable of the first sheet shows, tables first."""
    sheet = document.sheet()
    return [
        findComputedStyle(sheet, each.reference) for each in sheet.tables
    ] + [each.drawableStyle for each in listComputedDrawables(sheet)]


def testASaveKeepsTablesInTheOrderDrawn(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    sheet = document.sheet()
    for name in ("First", "Second", "Third"):
        sheet.tableAdd(name, 2, 2).cell("A1").value = name
    document.save(tmp_path / "ordered.numbers")
    document.drawableStyleUpdate("Sheet 1::Third", pybers.DrawableStyle(zIndex=1))
    sheet.tableAdd("Fourth", 2, 2)
    document.drawableStyleUpdate("Sheet 1::Fourth", pybers.DrawableStyle(zIndex=2))
    ordered = ["Third", "Fourth", "First", "Second"]
    assert [table.name for table in sheet.tables] == ordered
    document.save(tmp_path / "ordered.numbers")
    saved = pybers.open(tmp_path / "ordered.numbers").sheet().tables
    assert [table.name for table in saved] == ordered
    assert [table.name for table in sheet.tables] == ordered
    assert saved[0].cell("A1").value == "Third"


def testAnUnplacedTableIgnoresOnesPlacedAfterIt(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    sheet = document.sheet()
    sheet.tableAdd("First", 2, 2)
    sheet.tableAdd("Placed", 2, 2, pybers.DrawableStyle(left=360, top=180))
    assert [each.top for each in listComputedStyles(document)] == [0, 180]
    document.save(tmp_path / "placed.numbers")
    assert [each.top for each in listComputedStyles(document)] == [0, 180]


def testAnUnplacedDrawableStaysBelowATableThatGrowsUntilItIsSaved(
    tmp_path: Path,
) -> None:
    document = pybers.create("en_US")
    sheet = document.sheet()
    first = sheet.tableAdd("First", 2, 2)
    sheet.tableAdd("Second", 2, 2)
    sheet.textBoxAdd("Lorem ipsum")
    document.validate()
    before = [each.top for each in listComputedStyles(document)]
    first.rowAdd(1, 10)
    computed = listComputedStyles(document)
    assert [each.top for each in computed] == [
        before[0], *(None if each is None else each + 10 * 24 for each in before[1:])
    ]
    rebuilt = pybers.parseJsonForm(pybers.formatJsonForm(document))
    assert isinstance(rebuilt, pybers.Document)
    assert listComputedStyles(rebuilt) == computed
    document.save(tmp_path / "placed.numbers")
    assert listComputedStyles(document) == computed
    assert listComputedStyles(pybers.open(tmp_path / "placed.numbers")) == computed


def testALongSessionOfEditsSavesOnceItIsValid(tmp_path: Path) -> None:
    document = buildCosts()
    for count in range(3):
        document.sheet().tableAdd(f"More {count}", 3, 3)
        document.trackStyleUpdate(f"Sheet 1::More {count}::2", hide)
        document.validate()
        document.save(tmp_path / "session.numbers")
    reopened = pybers.open(tmp_path / "session.numbers")
    assert len(reopened.sheet().tables) == 4
    assert len(reopened.select("::*:hidden-row")) == 6
