# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Setting a row's height and a column's width, on its own or with every other matched.

`135` is a row and a column Numbers was given 5 points in its inspector, `133` one of
each set through its scripting, and `56-structure-base` holds merges and formulas.
"""

import shutil
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath, runCommand
from pybers import AUTO, TrackStyle, TrackVisibility

least: Decimal = Decimal("8.35")
place: str = "Sheet 1::Costs"


@pytest.fixture
def document() -> pybers.Document:
    created = pybers.create("en_US")
    created.sheet().tableAdd("Costs", 5, 4)
    return created


@pytest.fixture
def path(document: pybers.Document, tmp_path: Path) -> Path:
    document.save(tmp_path / "costs.numbers")
    return tmp_path / "costs.numbers"


def testAScriptSizesOneRowAndOneColumnAndReopensThem(
    document: pybers.Document, tmp_path: Path
) -> None:
    document.trackStyleUpdate(f"{place}::3", TrackStyle(height=40))
    document.trackStyleUpdate(f"{place}::B", TrackStyle(width=Decimal("90.5")))
    document.save(tmp_path / "sized.numbers")
    table = pybers.open(tmp_path / "sized.numbers").table()
    assert table.trackStyleFind("3").height == 40
    assert table.trackStyleFind("2").height is AUTO
    assert table.trackStyleFind("B").width == Decimal("90.5")
    assert table.trackStyleFind("A").width == 72
    assert table.drawableStyle.width == 3 * 72 + Decimal("90.5")


def testARowReturnsToItsAutomaticHeight(path: Path, tmp_path: Path) -> None:
    document = pybers.open(path)
    before = document.table().drawableStyle.height
    document.trackStyleUpdate(f"{place}::3", TrackStyle(height=40))
    document.save(tmp_path / "sized.numbers")
    reopened = pybers.open(tmp_path / "sized.numbers")
    assert reopened.trackStyleUpdate(f"{place}::3", TrackStyle(height=AUTO)).changed
    reopened.save(tmp_path / "automatic.numbers")
    table = pybers.open(tmp_path / "automatic.numbers").table()
    assert table.trackStyleFind("3").height is AUTO
    assert table.drawableStyle.height == before


@pytest.mark.parametrize("size", [Decimal(1), Decimal(5), Decimal("8.35")])
def testASizeBelowTheNarrowestTrackIsStoredAsNumbersStoresIt(
    size: Decimal, document: pybers.Document
) -> None:
    typed = pybers.open(findDocumentPath("135-track-sizes-typed")).table("Typed")
    document.trackStyleUpdate(f"{place}::1", TrackStyle(height=size))
    document.trackStyleUpdate(f"{place}::A", TrackStyle(width=size))
    table = document.table()
    assert table.trackStyleFind("1").height == typed.trackStyleFind("1").height == least
    assert table.trackStyleFind("A").width == typed.trackStyleFind("A").width == least


def testALargeSizeIsStoredWhole(document: pybers.Document, tmp_path: Path) -> None:
    measured = pybers.open(findDocumentPath("133-track-limits")).table("Heights")
    document.trackStyleUpdate(f"{place}::1", TrackStyle(height=1_000_000))
    document.save(tmp_path / "large.numbers")
    reopened = pybers.open(tmp_path / "large.numbers").table()
    assert reopened.trackStyleFind("1") == measured.trackStyleFind("8")


@pytest.mark.parametrize(("track", "style"), [
    ("A", TrackStyle(width=72)), ("1", TrackStyle(height=AUTO)),
    ("1", TrackStyle(TrackVisibility.VISIBLE, height=AUTO)),
])
def testASizeATrackAlreadyHasChangesNothing(
    track: str, style: TrackStyle, document: pybers.Document
) -> None:
    before = pybers.formatJsonForm(document)
    changes = document.trackStyleUpdate(f"{place}::{track}", style)
    assert len(changes.changes) == 1 and not changes.changed
    assert pybers.formatJsonForm(document) == before


def testSizingKeepsEveryValueFormulaMergeAndDrawable(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("56-structure-base"))
    table = document.table("Table 1")
    cells, merges = dict(table.cells), tuple(table.mergeRanges)
    others = [each.drawableStyle for each in document.sheet().tables[1:]]
    document.trackStyleUpdate("Sheet 1::Table 1::2:5", TrackStyle(height=50))
    document.trackStyleUpdate("Sheet 1::Table 1::B:C", TrackStyle(width=30))
    document.save(tmp_path / "sized.numbers")
    saved = pybers.open(tmp_path / "sized.numbers")
    assert saved.table("Table 1").cells == cells
    assert tuple(saved.table("Table 1").mergeRanges) == merges
    assert [each.drawableStyle for each in saved.sheet().tables[1:]] == others


def testAHiddenRowTakesAHeightAndStaysHidden(document: pybers.Document) -> None:
    document.trackStyleUpdate(f"{place}::3", TrackStyle(TrackVisibility.COLLAPSE))
    document.trackStyleUpdate(f"{place}::3", TrackStyle(height=40))
    assert document.table().trackStyleFind("3") == TrackStyle(
        TrackVisibility.COLLAPSE, height=40
    )


def testAHeightSizesTheRowsAndSkipsTheColumns(document: pybers.Document) -> None:
    changes = document.trackStyleUpdate(
        f"{place}::1, {place}::B", TrackStyle(height=40)
    )
    assert [str(each.reference) for each in changes.changes] == [f"{place}::1"]
    assert [(each.place, each.reason) for each in changes.skipped] == [
        (f"{place}::B", "offers no height")
    ]


@pytest.mark.parametrize(("style", "message"), [
    (TrackStyle(height=0), "A track size must be greater than 0"),
    (TrackStyle(height=-5), "A track size must be greater than 0"),
    (TrackStyle(width=Decimal("NaN")), "is not a finite number"),
    (TrackStyle(width=Decimal("1e40")), "is larger than a document can store"),
])
def testASizeNoTrackCanTakeIsRejectedAndNothingChanges(
    style: TrackStyle, message: str, document: pybers.Document
) -> None:
    before = pybers.formatJsonForm(document)
    with pytest.raises(pybers.WriteError, match=message):
        document.trackStyleUpdate(f"{place}::1, {place}::A", style)
    assert pybers.formatJsonForm(document) == before


def testAJsonFormCarriesEachSize(document: pybers.Document) -> None:
    document.trackStyleUpdate(f"{place}::3", TrackStyle(height=40))
    document.trackStyleUpdate(f"{place}::B", TrackStyle(width=90))
    rebuilt = pybers.parseJsonForm(pybers.formatJsonForm(document))
    assert isinstance(rebuilt, pybers.Document)
    assert rebuilt.table() == document.table()
    document.trackStyleUpdate(f"{place}::3", TrackStyle(height=41))
    assert rebuilt.table() != document.table()


def testTheCommandSizesARowAndPrintsWhatPastesBack(path: Path) -> None:
    sized = runCommand("update", path, f"{place}::3", "--track-style", "height: 40pt")
    assert sized.exit_code == 0, sized.output
    assert "Track style: height: 40pt" in sized.stdout
    written = path.read_bytes()
    again = runCommand("update", path, f"{place}::3", "--track-style", "height: 40pt")
    assert "Nothing written: already set" in again.stderr
    assert path.read_bytes() == written
    automatic = runCommand(
        "update", path, f"{place}::3", "--track-style", "height: auto"
    )
    assert automatic.exit_code == 0, automatic.output
    assert pybers.open(path).table().trackStyleFind("3").height is AUTO


def testTheCommandSizesEveryColumnMatched(path: Path) -> None:
    result = runCommand("update", path, f"{place}::B:C", "--track-style", "width: 90pt")
    assert result.exit_code == 0, result.output
    table = pybers.open(path).table()
    assert [table.trackStyleFind(each).width for each in "ABCD"] == [72, 90, 90, 72]


def testTheCommandSkipsAColumnGivenAHeight(path: Path) -> None:
    result = runCommand("update", path, f"{place}::B", "--track-style", "height: 40pt")
    assert "offers no height" in result.stderr
    assert "Nothing written: every match skipped" in result.stderr


def testAPreviewSizesNothing(path: Path) -> None:
    copy = Path(shutil.copyfile(path, path.with_name("before.numbers")))
    runCommand(
        "update", path, f"{place}::3", "--track-style", "height: 40pt", "--preview"
    )
    assert path.read_bytes() == copy.read_bytes()
