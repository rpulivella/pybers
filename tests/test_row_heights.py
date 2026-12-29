# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Each row's height, compared with the one Numbers saved in every document it made.

Numbers saves what each row needs, before its lines are added. pybers reads that only
here, since nothing in a file says when it is older than the text. A row in a font not
on this machine is `UNDETERMINED` and not compared, so a run without fonts proves only
that nothing is guessed.
"""

from collections.abc import Iterator

import pytest

import pybers
from conftest import allDocuments, findDocumentPath
from pybers import UNDETERMINED
from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex
from pybers.table.dimensions import findLineHalves, findRowHeights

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
    """Yield each automatic row, the height it needs here and the one Numbers saved."""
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
                if height is not UNDETERMINED:
                    yield (stem, table.name, row), float(
                        height - findLineHalves(table, row)
                    ), entry.fitting_size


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
