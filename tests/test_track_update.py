# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Hiding and showing rows and columns, compared with what Numbers writes.

Each `129` and `130` measurement is its base with one change a person made in Numbers,
so making the same change here must leave the same hidden states.
"""

import shutil
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath, goldenDirectory, runCommand
from pybers import TrackStyle, TrackVisibility
from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex

hide: TrackStyle = TrackStyle(TrackVisibility.COLLAPSE)
show: TrackStyle = TrackStyle(TrackVisibility.VISIBLE)
base: str = "129-tracks-base"
filterAndPerson: str = "129h-filter-and-person-hide-a-row"
created: str = "00-created-tables-added-by-pybers"


def openDocument(stem: str) -> pybers.Document:
    golden = goldenDirectory / f"{stem}.numbers"
    return pybers.open(golden if golden.exists() else findDocumentPath(stem))


def readHiddenStates(path: Path) -> tst.HiddenStatesOwnerArchive:
    """Return the first table's hidden states, unordered and without its filters.

    Two documents number a filter's archive apart, and a table pybers created holds
    none until Numbers saves it.
    """
    index = ArchiveIndex(readPackage(path))
    table = pybers.open(path).sheets[0].tables[0]
    assert table._identifier is not None
    info = index.identifierResolve(table._identifier, tst.TableInfoArchive)
    owner = index.resolve(info.tableModel, tst.TableModelArchive).hidden_states_owner
    for states in owner.hidden_states:
        for extent in (
            states.row_hidden_state_extent, states.column_hidden_state_extent
        ):
            extent.ClearField("filter_set")
            extent.ClearField("needs_to_update_filter_set_for_import")
            ordered = sorted(
                each.SerializeToString() for each in extent.base_hidden_states
            )
            del extent.base_hidden_states[:]
            extent.base_hidden_states.extend(
                tst.HiddenStateExtentArchive.RowOrColumnState.FromString(each)
                for each in ordered
            )
    return owner


def listHidden(table: pybers.Table) -> list[str]:
    """Return each hidden row, then each hidden column, `3` or `B`."""
    return [
        str(each).split("::")[-1]
        for each in (*table.select(":hidden-row"), *table.select(":hidden-column"))
    ]


@pytest.mark.parametrize(("start", "selector", "style", "numbers"), [
    (base, "4", hide, "129b-row-hidden"),
    (base, "B", hide, "129c-column-hidden"),
    ("129b-row-hidden", "4", show, base),
    ("129g-filter-hides-rows", "3", hide, filterAndPerson),
    (filterAndPerson, "3", show, "129g-filter-hides-rows"),
    ("130-header-tracks-base", "*:header", hide, None),
    (created, "2", hide, "129j-row-hidden-in-a-created-table"),
    (created, "B", hide, "129k-column-hidden-in-a-created-table"),
])
def testAChangeWritesWhatNumbersWrites(
    start: str, selector: str, style: TrackStyle, numbers: str | None, tmp_path: Path
) -> None:
    document = openDocument(start)
    changes = document.trackStyleUpdate(f"Sheet 1::Table 1::{selector}", style)
    if numbers is None:
        # Header rows and header columns together fill neither, so they are cells.
        assert not changes.changes and changes.skipped
        return
    assert changes.changed and not changes.skipped
    document.save(tmp_path / "changed.numbers")
    assert readHiddenStates(tmp_path / "changed.numbers") == readHiddenStates(
        findDocumentPath(numbers)
    )


def testEveryHeaderAndFooterIsHiddenAsNumbersHidesThem(tmp_path: Path) -> None:
    document = openDocument("130-header-tracks-base")
    place = "Sheet 1::Table 1"
    document.trackStyleUpdate(f"{place}::1:2, {place}::7:8, {place}::A:B", hide)
    document.save(tmp_path / "hidden.numbers")
    assert readHiddenStates(tmp_path / "hidden.numbers") == readHiddenStates(
        findDocumentPath("130c-every-header-and-footer-hidden")
    )


@pytest.mark.parametrize(("stem", "selector", "style"), [
    ("129b-row-hidden", "4", hide), (base, "4", show), (filterAndPerson, "3", hide),
])
def testATrackAlreadyAsAskedChangesNothing(
    stem: str, selector: str, style: TrackStyle
) -> None:
    changes = openDocument(stem).trackStyleUpdate(
        f"Sheet 1::Table 1::{selector}", style
    )
    assert len(changes.changes) == 1 and not changes.changed


@pytest.mark.parametrize(("stem", "selector", "style", "message"), [
    ("129g-filter-hides-rows", "Table 1::1", show,
     "`Sheet 1::Table 1::1` is hidden by a filter. Change the filter in Numbers to "
     "show it. Nothing was written."),
    ("131b-pivot-tracks-hidden", "Table 1-1::4", show,
     "`Sheet 1::Table 1-1::4` is hidden by a collapsed category. Expand the category "
     "in Numbers to show it. Nothing was written."),
    (base, "Table 1::1:6", hide,
     "`Sheet 1::Table 1` cannot have every body row hidden. Leave at least one body "
     "row visible. Nothing was written."),
    ("130-header-tracks-base", "Table 1::3:6", hide,
     "`Sheet 1::Table 1` cannot have every body row hidden. Leave at least one body "
     "row visible. Nothing was written."),
    ("130-header-tracks-base", "Table 1::C:F", hide,
     "`Sheet 1::Table 1` cannot have every body column hidden. Leave at least one "
     "body column visible. Nothing was written."),
    ("129g-filter-hides-rows", "Table 1::4:6", hide,
     "`Sheet 1::Table 1` cannot have every body row hidden. Leave at least one body "
     "row visible. Nothing was written."),
])
def testARejectedChangeSaysWhyAndLeavesTheTable(
    stem: str, selector: str, style: TrackStyle, message: str
) -> None:
    document = openDocument(stem)
    before = [listHidden(each) for each in document.sheet().tables]
    with pytest.raises(pybers.WriteError) as raised:
        document.trackStyleUpdate(f"Sheet 1::{selector}", style)
    assert str(raised.value) == message
    assert [listHidden(each) for each in document.sheet().tables] == before


def testALockedTableHidesNothing() -> None:
    document = openDocument(base)
    document.drawableStyleUpdate("Sheet 1::Table 1", pybers.DrawableStyle(lock=True))
    with pytest.raises(pybers.WriteError, match="is locked"):
        document.trackStyleUpdate("Sheet 1::Table 1::3", hide)


def testAStyleStatingNothingIsRejected() -> None:
    with pytest.raises(pybers.WriteError, match="states no property"):
        openDocument(base).trackStyleUpdate("Sheet 1::Table 1::3", TrackStyle())


def testEveryPartThatIsNoTrackIsSkippedAndTheRestChange() -> None:
    document = openDocument(base)
    place = "Sheet 1::Table 1"
    changes = document.trackStyleUpdate(
        f"Sheet 1, {place}, {place}::A1, {place}::A1:E6, {place}::2", hide
    )
    assert [each.reason for each in changes.skipped] == [
        f"is a {kind}, not a whole row or column"
        for kind in ("sheet", "table", "cell", "range of cells")
    ]
    assert listHidden(document.table()) == ["2"]


def testAScriptHidesEveryThirdRowAndShowsThemAgain(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    table = document.sheet().tableAdd("Costs", 7, 3)
    document.trackStyleUpdate("Sheet 1::Costs::*:nth-row(3n)", hide)
    assert listHidden(table) == ["3", "6"]
    assert table.drawableStyle.height is pybers.AUTO
    document.save(tmp_path / "costs.numbers")
    reopened = pybers.open(tmp_path / "costs.numbers")
    assert listHidden(reopened.table()) == ["3", "6"]
    reopened.trackStyleUpdate("Sheet 1::Costs::*:hidden-row", show)
    assert listHidden(reopened.table()) == []


def testAHiddenTrackStaysHiddenAsOthersMoveAroundIt(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    table = document.sheet().tableAdd("Costs", 5, 4)
    document.trackStyleUpdate("Sheet 1::Costs::3, Sheet 1::Costs::C", hide)
    document.save(tmp_path / "costs.numbers")
    table.rowAdd(1, 2)
    table.columnRemove("A")
    document.save(tmp_path / "costs.numbers")
    assert listHidden(pybers.open(tmp_path / "costs.numbers").table()) == ["5", "B"]
    table.rowRemove(5)
    document.save(tmp_path / "costs.numbers")
    assert listHidden(pybers.open(tmp_path / "costs.numbers").table()) == ["B"]


def testAJsonFormGivesACreatedTableItsHiddenTracks(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().tableAdd("Costs", 4, 4)
    document.trackStyleUpdate("Sheet 1::Costs::2, Sheet 1::Costs::D", hide)
    rebuilt = pybers.parseJsonForm(pybers.formatJsonForm(document))
    assert isinstance(rebuilt, pybers.Document)
    rebuilt.save(tmp_path / "rebuilt.numbers")
    assert listHidden(pybers.open(tmp_path / "rebuilt.numbers").table()) == ["2", "D"]


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return Path(shutil.copyfile(findDocumentPath(base), tmp_path / "tracks.numbers"))


def testTheCommandHidesAndShowsARow(path: Path) -> None:
    row = "Sheet 1::Table 1::4"
    hidden = runCommand("update", path, row, "--track-style", "visibility: collapse")
    assert hidden.exit_code == 0, hidden.output
    assert "Track style: visibility: collapse" in hidden.stdout
    assert listHidden(pybers.open(path).table()) == ["4"]
    again = runCommand("update", path, row, "--track-style", "visibility: collapse")
    assert "Nothing written: already set" in again.stderr
    shown = runCommand("update", path, row, "--track-style", "visibility: visible")
    assert shown.exit_code == 0, shown.output
    assert listHidden(pybers.open(path).table()) == []


@pytest.mark.parametrize(("selector", "style", "message"), [
    ("4", "visibility: hidden", "'hidden' is not a visibility. The choices are "
                                "visible and collapse."),
    ("4", "visibility: filter", "'filter' is not a visibility."),
    ("4", "size: 5pt", "'size' is not a track style property."),
    ("B", "width: auto", "A column's width is never automatic."),
    ("4", "height: 0pt", "A track size must be greater than 0."),
    ("4", "height: tall", "The height 'tall' is not a length in points."),
    ("1:6", "visibility: collapse", "cannot have every body row hidden"),
])
def testTheCommandRejectsWhatItCannotDo(
    path: Path, selector: str, style: str, message: str
) -> None:
    before = path.read_bytes()
    result = runCommand(
        "update", path, f"Sheet 1::Table 1::{selector}", "--track-style", style
    )
    assert result.exit_code != 0
    assert message in " ".join(result.stderr.split())
    assert path.read_bytes() == before


def testTheCommandSkipsARangeOfCells(path: Path) -> None:
    result = runCommand(
        "update", path, "Sheet 1::Table 1::A1:B2", "--track-style",
        "visibility: collapse",
    )
    assert "is a range of cells, not a whole row or column" in result.stderr
    assert "Nothing written: every match skipped" in result.stderr


def testAFilterMayHideEveryRowWhileAPersonHidesTheRest(tmp_path: Path) -> None:
    document = openDocument("130-header-tracks-base")
    table = document.table()
    table._placement.hiddenRows = dict.fromkeys(
        table._rowIdentities[2:6], (TrackVisibility.FILTER,)
    )
    document.trackStyleUpdate("Sheet 1::Table 1::1, Sheet 1::Table 1::C", hide)
    document.save(tmp_path / "filtered.numbers")
    assert listHidden(table) == ["1", "3", "4", "5", "6", "C"]
