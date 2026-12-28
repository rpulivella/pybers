# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Reading which rows and columns a table hides, and what hides each.

Numbers made every document read here. `129h` hides row 3 by a person and rows 1 to 3
by a filter, `129c` column B by a person, and `130c` every header and footer.
"""

import pytest

import pybers
from conftest import findDocumentPath, runShowCommand
from pybers import TrackStyle, TrackVisibility, TrackVisibilitySource

visible, collapse = TrackVisibility.VISIBLE, TrackVisibility.COLLAPSE
person, filtered = TrackVisibilitySource.PERSON, TrackVisibilitySource.FILTER
filterAndPerson: str = "129h-filter-and-person-hide-a-row"


def readTable(stem: str) -> pybers.Table:
    return pybers.open(findDocumentPath(stem)).table()


def listSelected(stem: str, selector: str) -> list[str]:
    return [str(each).split("::")[-1] for each in readTable(stem).select(selector)]


@pytest.mark.parametrize(("row", "stated", "shown", "sources"), [
    ("1", visible, collapse, (filtered,)),
    ("3", collapse, collapse, (person, filtered)),
    ("4", visible, visible, ()),
])
def testARowStatesWhatAPersonSetAndComputesWhatShows(
    row: str, stated: TrackVisibility, shown: TrackVisibility,
    sources: tuple[TrackVisibilitySource, ...],
) -> None:
    table = readTable(filterAndPerson)
    assert table.trackStyleFind(row) == TrackStyle(stated)
    assert table.trackStyleComputed(row) == TrackStyle(shown, sources)


def testAColumnReadsAsARowDoes() -> None:
    table = readTable("129c-column-hidden")
    assert table.trackStyleComputed("B") == TrackStyle(collapse, (person,))
    assert table.trackStyleComputed("A") == TrackStyle(visible, ())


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
    assert table.trackStyleComputed("3") == TrackStyle(collapse, (person,))
    assert table.trackStyleComputed("1") == TrackStyle(visible, ())
    assert table == document.table()


def testTwoTablesHidingDifferentRowsAreNotEqual() -> None:
    assert readTable("129-tracks-base") != readTable("129b-row-hidden")


def testAScriptListsWhyEachRowIsHidden() -> None:
    table = readTable(filterAndPerson)
    found = {
        str(track): table.trackStyleComputed(track).visibilitySources
        for track in table.select(":hidden-row")
        if isinstance(track, pybers.CellRange)
    }
    assert found["Sheet 1::Table 1::3"] == (person, filtered)


@pytest.mark.parametrize(("stem", "track", "lines"), [
    (filterAndPerson, "4", []),
    ("129b-row-hidden", "4", ["Track style: visibility: collapse"]),
    (filterAndPerson, "1", [
        "Track style computed: visibility: collapse; visibility-sources: filter",
    ]),
    (filterAndPerson, "3", [
        "Track style: visibility: collapse",
        "Track style computed: visibility: collapse; visibility-sources: person filter",
    ]),
    (filterAndPerson, "3:4", []),
])
def testTheCommandShowsOnlyWhatHidesATrack(
    stem: str, track: str, lines: list[str]
) -> None:
    shown = runShowCommand(findDocumentPath(stem), f"Sheet 1::Table 1::{track}").stdout
    assert [
        each.strip() for each in shown.splitlines() if "Track style" in each
    ] == lines


def testTheCommandListsATablesHiddenTracksOnItsLine() -> None:
    shown = runShowCommand(
        findDocumentPath("130c-every-header-and-footer-hidden"), "Sheet 1::Table 1"
    ).stdout
    assert "hidden rows 1:2, 7:8  hidden columns A:B" in shown
    assert "hidden" not in runShowCommand(
        findDocumentPath("129d-row-and-column-shown"), "Sheet 1::Table 1"
    ).stdout.splitlines()[1]
