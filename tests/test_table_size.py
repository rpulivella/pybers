# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table's width and height, read from its visible tracks and set by scaling them.

`56-structure-base` hides row 9 and column H of `Table 1`, eight columns and twelve rows
at their defaults. `41-table-geometry`'s `Table 1-1-1-1` holds rows of 12, 12, 24, 12
and 12 points. Each measurement beside them is one size set through Numbers' scripting.
"""

import shutil
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import findDocumentPath, runCommand
from pybers import DrawableStyle
from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex
from pybers.table._form import buildTableForm

structure, geometry = "56-structure-base", "41-table-geometry"


def readTable(path: Path, name: str = "Table 1") -> pybers.Table:
    return pybers.open(path).sheet().table(name)


def readHeaders(path: Path, name: str) -> list[list[tuple[int, float, int, int]]]:
    """Return each row header, then each column header, as Numbers stores them."""
    index = ArchiveIndex(readPackage(path))
    for identifier in index.byIdentifier:
        try:
            model = index.identifierResolve(identifier, tst.TableModelArchive)
        except Exception:  # noqa: BLE001, S112
            continue
        if model.table_name != name:
            continue
        store = model.base_data_store
        return [
            [
                (header.index, header.size, header.hidingState, header.numberOfCells)
                for reference in references
                for header in index.resolve(reference, tst.HeaderStorageBucket).headers
            ]
            for references in (list(store.rowHeaders.buckets), [store.columnHeaders])
        ]
    raise AssertionError(name)


def buildSize(field: str, given: int) -> DrawableStyle:
    if field == "width":
        return DrawableStyle(width=Decimal(given))
    return DrawableStyle(height=Decimal(given))


def testAHiddenRowOrColumnCountsTowardNoSize() -> None:
    style = readTable(findDocumentPath(structure)).drawableStyle
    assert (style.width, style.height) == (Decimal(686), Decimal("219.229252"))


@pytest.mark.parametrize(("base", "measurement", "name", "field", "given"), [
    (structure, "56i-table-widened", "Table 1", "width", 600),
    (structure, "56j-table-heightened", "Table 1", "height", 400),
    (structure, "56k-table-height-shrunk", "Table 1", "height", 40),
    (geometry, "41b-table-height-shrunk", "Table 1-1-1-1", "height", 20),
    (geometry, "41c-table-width-shrunk", "Table 1", "width", 5),
])
def testATableResizedStoresTheSizesNumbersStores(
    base: str, measurement: str, name: str, field: str, given: int, tmp_path: Path
) -> None:
    document = pybers.open(findDocumentPath(base))
    document.drawableStyleUpdate(f"Sheet 1::{name}", buildSize(field, given))
    document.save(tmp_path / "resized.numbers")
    assert readHeaders(tmp_path / "resized.numbers", name) == readHeaders(
        findDocumentPath(measurement), name
    )


def testATrackBelowTheFloorReportsTheSizeNumbersDraws() -> None:
    document = pybers.open(findDocumentPath(geometry))
    (change,) = document.drawableStyleUpdate(
        "Sheet 1::Table 1-1-1-1", DrawableStyle(height=Decimal(20))
    ).changes
    assert change.drawableStyleAfter is not None
    assert change.drawableStyleAfter.height == Decimal("41.75")
    assert document.sheet().table("Table 1-1-1-1").drawableStyle.height == Decimal(
        "41.75"
    )


def testATableGivenItsOwnSizeChangesNothing() -> None:
    document = pybers.open(findDocumentPath(structure))
    (change,) = document.drawableStyleUpdate(
        "Sheet 1::Table 1",
        DrawableStyle(width=Decimal(686), height=Decimal("219.229252")),
    ).changes
    assert not change.changed
    assert document.sheet().table("Table 1")._placement.columnWidths == {}


def testAResizedTableMovesNoOtherDrawable() -> None:
    document = pybers.open(findDocumentPath("121-drawables-base"))
    before = [each.drawableStyle for each in document.sheet().drawables]
    document.drawableStyleUpdate("Sheet 1::Table 1", DrawableStyle(width=Decimal(900)))
    assert [each.drawableStyle for each in document.sheet().drawables] == before


def testATableShowingNoColumnRejectsAWidth() -> None:
    document = pybers.open(findDocumentPath(structure))
    table = document.sheet().table("Table 1")
    table._placement.hiddenColumns = dict.fromkeys(
        table._columnIdentities, (pybers.TrackVisibilitySource.PERSON,)
    )
    with pytest.raises(pybers.WriteError) as caught:
        document.drawableStyleUpdate(
            "Sheet 1::Table 1", DrawableStyle(width=Decimal(600))
        )
    assert str(caught.value) == (
        "Changing `width` on `Sheet 1::Table 1` is not supported, since every column "
        "is hidden. Nothing was written."
    )


def testHidingARowIsRejectedOnSave(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath(structure))
    table = document.sheet().table("Table 1")
    table._placement.hiddenRows[table._rowIdentities[0]] = (
        pybers.TrackVisibilitySource.PERSON,
    )
    with pytest.raises(pybers.WriteError) as caught:
        document.save(tmp_path / "hidden.numbers")
    assert str(caught.value) == (
        "Hiding or showing a row or column of `Sheet 1::Table 1` is not supported. "
        "Nothing was written."
    )
    assert not (tmp_path / "hidden.numbers").exists()


def testAFormCarriesEachHiddenRowAndColumnByNumber() -> None:
    form = buildTableForm(readTable(findDocumentPath(structure)))
    assert (list(form.rowStyles), list(form.columnStyles)) == ([9], [8])


def testACreatedTableTakesItsWidth(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().tableAdd("Sized", 3, 4, DrawableStyle(width=Decimal(400)))
    document.save(tmp_path / "sized.numbers")
    table = readTable(tmp_path / "sized.numbers", "Sized")
    assert table.drawableStyle.width == Decimal(400)


def testTheCommandResizesATable(tmp_path: Path) -> None:
    path = Path(shutil.copyfile(findDocumentPath(structure), tmp_path / "s.numbers"))
    result = runCommand(
        "update", path, "Sheet 1::Table 1", "--drawable-style", "width: 600pt"
    )
    assert result.exit_code == 0, result.output
    assert readHeaders(path, "Table 1") == readHeaders(
        findDocumentPath("56i-table-widened"), "Table 1"
    )
