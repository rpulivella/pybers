# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Reading each row's height, each column's width, and what hides either.

Numbers made every document read here. `129h` hides row 3 by a person and rows 1 to 3
by a filter, `129c` column B by a person, and `130c` every header and footer. In
`131b`, `Table 1-1` groups its rows into categories, and West, rows 4 and 5, is
collapsed.
"""

from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath, runShowCommand
from pybers import TrackStyle, TrackVisibility

visible, collapse = TrackVisibility.VISIBLE, TrackVisibility.COLLAPSE
filtered, category = TrackVisibility.FILTER, TrackVisibility.CATEGORY
filterAndPerson: str = "129h-filter-and-person-hide-a-row"
pivot: str = "131b-pivot-tracks-hidden"


def readTable(stem: str) -> pybers.Table:
    return pybers.open(findDocumentPath(stem)).table()


def listSelected(stem: str, selector: str) -> list[str]:
    return [str(each).split("::")[-1] for each in readTable(stem).select(selector)]


@pytest.mark.parametrize(("row", "stated", "shown"), [
    ("1", visible, filtered), ("3", collapse, filtered), ("4", visible, visible),
])
def testARowStatesWhatAPersonSetAndComputesWhatShows(
    row: str, stated: TrackVisibility, shown: TrackVisibility
) -> None:
    table = readTable(filterAndPerson)
    assert table.trackStyleFind(row).visibility is stated
    assert table.trackStyleComputed(row).visibility is shown


def testAColumnReadsAsARowDoes() -> None:
    table = readTable("129c-column-hidden")
    assert table.trackStyleComputed("B").visibility is collapse
    assert table.trackStyleComputed("A").visibility is visible


@pytest.mark.parametrize("address", ["A1", "A3:E3", "3:4", "A:B", "3, 4"])
def testAnAddressOfNoSingleTrackIsRejected(address: str) -> None:
    with pytest.raises(pybers.ReferenceError, match="selects no single row or column"):
        readTable(filterAndPerson).trackStyleFind(address)


@pytest.mark.parametrize("address", ["9", "Z"])
def testATrackOutsideTheTableIsRejected(address: str) -> None:
    with pytest.raises(pybers.ReferenceError):
        readTable(filterAndPerson).trackStyleComputed(address)


@pytest.mark.parametrize(("stem", "selector", "written"), [
    (filterAndPerson, ":hidden-row", ["1", "2", "3"]),
    (filterAndPerson, ":not(:hidden-row)", ["4", "5", "6"]),
    (filterAndPerson, ":hidden-column", []),
    ("129c-column-hidden", "*:hidden-column", ["B"]),
    ("129c-column-hidden", "3:hidden-column", ["B3"]),
    ("130c-every-header-and-footer-hidden", ":hidden-row", ["1", "2", "7", "8"]),
    ("130c-every-header-and-footer-hidden", ":footer:hidden-row", ["7", "8"]),
    ("129d-row-and-column-shown", ":hidden-row", []),
])
def testAHiddenTrackIsSelectedByItsState(
    stem: str, selector: str, written: list[str]
) -> None:
    assert listSelected(stem, selector) == written


def testAFormKeepsWhatAPersonHidAndShowsWhatOnlyAFilterDid() -> None:
    document = pybers.open(findDocumentPath(filterAndPerson))
    text = pybers.formatJsonForm(document)
    rebuilt = pybers.parseJsonForm(text)
    assert isinstance(rebuilt, pybers.Document)
    table = rebuilt.table()
    assert table.trackStyleComputed("3").visibility is collapse
    assert table.trackStyleComputed("1").visibility is visible
    assert table == document.table()


def testTwoTablesHidingDifferentRowsAreNotEqual() -> None:
    assert readTable("129-tracks-base") != readTable("129b-row-hidden")


def testAScriptListsWhyEachRowIsHidden() -> None:
    table = readTable(filterAndPerson)
    found = {
        str(track): table.trackStyleComputed(track).visibility
        for track in table.select(":hidden-row")
        if isinstance(track, pybers.CellRange)
    }
    assert found["Sheet 1::Table 1::3"] is filtered


def testARowOfACollapsedCategoryIsHiddenByIt() -> None:
    table = pybers.open(findDocumentPath(pivot)).table("Table 1-1")
    assert [str(each).split("::")[-1] for each in table.select(":hidden-row")] == [
        "4", "5"
    ]
    assert [table.cell(f"A{row}").value for row in (4, 5)] == ["West", "West"]
    assert table.trackStyleComputed("4").visibility is category
    assert table.trackStyleFind("4").visibility is visible


def testAnUncategorizedTableAndAPivotHideNoRow() -> None:
    document = pybers.open(findDocumentPath(pivot))
    for name in ("Table 1", "Table 1 Pivot"):
        assert document.table(name).select(":hidden-row") == ()


@pytest.mark.parametrize(("stem", "table", "row"), [
    ("129b-row-hidden", "Table 1", "4"), (filterAndPerson, "Table 1", "1"),
    (filterAndPerson, "Table 1", "3"), (pivot, "Table 1-1", "4"),
])
def testACellInAHiddenRowIsEditedAndStaysHidden(
    stem: str, table: str, row: str, tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath(stem))
    before = document.table(table).trackStyleComputed(row)
    changes = document.cellSet(
        f"Sheet 1::{table}::B{row}", "edited", cellStyle=pybers.CellStyle(padding=9)
    )
    assert changes.changed and not changes.skipped
    document.save(tmp_path / "edited.numbers")
    saved = pybers.open(tmp_path / "edited.numbers").table(table)
    assert saved.cell(f"B{row}").value == "edited"
    assert saved.trackStyleComputed(row) == before


@pytest.mark.parametrize("visibility", [filtered, category, TrackVisibility.PIVOT])
def testAVisibilityOnlyComputedIsNeverSet(visibility: TrackVisibility) -> None:
    with pytest.raises(pybers.WriteError) as raised:
        TrackStyle(visibility).validate()
    assert "Provide `visible` or `collapse` instead" in str(raised.value)


def testAFormulaWithNoTextLeavesTheRestOfItsDocumentReadable() -> None:
    document = pybers.open(findDocumentPath(pivot))
    assert document.table("Table 1 Pivot").cell("C2").formulaText is pybers.UNDETERMINED
    text = pybers.formatJsonForm(document)
    rebuilt = pybers.parseJsonForm(text)
    assert isinstance(rebuilt, pybers.Document)
    total = rebuilt.table("Table 1 Pivot").cell("C2")
    assert total.formula == document.table("Table 1 Pivot").cell("C2").formula
    assert "Formula text: unknown" in runShowCommand(findDocumentPath(pivot)).stdout


@pytest.mark.parametrize(("stem", "track", "lines"), [
    (filterAndPerson, "4", ["Track style: height: auto"]),
    (filterAndPerson, "B", ["Track style: width: 98pt"]),
    ("129b-row-hidden", "4", ["Track style: visibility: collapse; height: auto"]),
    (filterAndPerson, "1", [
        "Track style: height: auto", "Track style computed: visibility: filter",
    ]),
    (filterAndPerson, "3", [
        "Track style: visibility: collapse; height: auto",
        "Track style computed: visibility: filter",
    ]),
    (filterAndPerson, "3:4", []),
])
def testTheCommandShowsATracksSizeAndWhatHidesIt(
    stem: str, track: str, lines: list[str]
) -> None:
    shown = runShowCommand(findDocumentPath(stem), f"Sheet 1::Table 1::{track}").stdout
    # What an automatic height computes to is held by the dimensions tests.
    assert [
        each.strip().split("; height: 1")[0] for each in shown.splitlines()
        if "Track style" in each and "computed: height" not in each
    ] == lines


def testTheCommandListsATablesHiddenTracksOnItsLine() -> None:
    shown = runShowCommand(
        findDocumentPath("130c-every-header-and-footer-hidden"), "Sheet 1::Table 1"
    ).stdout
    assert "hidden rows 1:2, 7:8  hidden columns A:B" in shown
    assert "hidden" not in runShowCommand(
        findDocumentPath("129d-row-and-column-shown"), "Sheet 1::Table 1"
    ).stdout.splitlines()[1]
