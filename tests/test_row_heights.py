# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Each row's height, compared with the one Numbers saved in every document it made.

Numbers saves what each row needs, before its lines are added. pybers reads that only
here, since nothing in a file says when it is older than the text. A row is compared
wherever its font is, so a Mac also compares those in Apple's, and each row in a bundled
font is compared on every machine.
"""

from collections.abc import Iterator
from decimal import Decimal

import pytest

import pybers
from conftest import allDocuments, findDocumentPath
from pybers import UNDETERMINED
from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex
from pybers.table.dimensions import (
    findCellHeight,
    findLineHalves,
    findRowHeights,
)

# Rows pybers draws at another height than Numbers saved, each with its reason. One
# that comes to agree fails here, so none outlives its cause.
declaredDifferences: dict[tuple[str, str, int], str] = {
    ("99-cell-fill-in-a-created-table", "Fills", 1): "no cell style states a padding",
    ("99-cell-fill-in-a-created-table", "Fills", 2): "no cell style states a padding",
    ("116b-seravek-probe-saved", "Seravek", 1): "wraps within a point of the edge",
}
# Tables whose thousands of rows repeat a few, compared by their first.
comparedRows: int = 300


def iterateFittedRows(stem: str) -> Iterator[tuple[tuple[str, str, int], float, float]]:
    """Yield each automatic row, the height it needs here and the one Numbers saved.

    A row holding text in a font not here is unknown, and then the cell Numbers saved
    as deciding its height is compared alone, where that cell's own font is here.
    """
    path = findDocumentPath(stem)
    index = ArchiveIndex(readPackage(path))
    for sheet in pybers.open(path).sheets:
        for table in sheet.tables:
            assert table._identifier is not None
            info = index.identifierResolve(table._identifier, tst.TableInfoArchive)
            entries = info.layout_engine.width_height_cache.rows_fitting_entries
            if len(entries) != table.rowCount or table.rowCount > comparedRows:
                continue
            heights = findRowHeights(table)
            for row, (identity, entry) in enumerate(
                zip(table._rowIdentities, entries, strict=True), start=1
            ):
                height = heights.get(identity, UNDETERMINED)
                if identity in table._placement.rowHeights or not entry.fitting_size:
                    continue
                needed = (
                    findDecidingHeight(table, row, entry.fitting_index + 1)
                    if height is UNDETERMINED else height - findLineHalves(table, row)
                )
                if needed is not UNDETERMINED:
                    yield (stem, table.name, row), float(needed), entry.fitting_size


def findDecidingHeight(
    table: pybers.Table, row: int, column: int
) -> Decimal | UNDETERMINED:
    """Return the height one cell needs, unknown for a merge, which other rows share."""
    where = pybers.CellAddress(row, column)
    if column > table.colCount or table.mergeFind(where) is not None:
        return UNDETERMINED
    return findCellHeight(table, where, column, {})


@pytest.mark.parametrize("stem", [each.stem for each in allDocuments])
def testEveryRowNeedsTheHeightNumbersSaved(stem: str) -> None:
    compared = list(iterateFittedRows(stem))
    differing = {
        place for place, needed, saved in compared
        if needed != pytest.approx(saved, abs=0.05)
    }
    declared = {
        place for place, _, _ in compared if place in declaredDifferences
    }
    assert differing == declared


@pytest.mark.usefixtures("withoutFonts")
@pytest.mark.parametrize(("stem", "table", "count"), [
    ("139-cell-dimensions", "FiraSans-Regular features", 25),
    ("139-cell-dimensions", "SourceSansPro-Regular features", 21),
    ("138-text-dimensions", "90 points wide", 3),
])
def testRowsInABundledFontAreComparedOnEveryMachine(
    stem: str, table: str, count: int
) -> None:
    compared = [place for place, _, _ in iterateFittedRows(stem) if place[1] == table]
    assert len(compared) == count
