# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A cell's four borders, read from the file and from the model between edits.

Measured against `100b-lines`, whose Border buttons write both facing sides of an
inner line and one side of an outer one, and `63d-fill-border-base`, where C3 and D3
store disagreeing strokes on the edge they share.
"""

from decimal import Decimal
from pathlib import Path

import pybers
from conftest import findDocumentPath
from pybers import (
    CellBorder,
    CellBorders,
    Color,
    FormulaReferenceRelocation,
    Stroke,
    StrokeSolid,
)

gridline = Stroke(width=Decimal("0.35"), color=Color.black, pattern=StrokeSolid())


def isStrokeless(borders: CellBorders) -> bool:
    """Report whether a cell stores no stroke of its own on any side."""
    return all(
        side is None or side.stroke is None
        for side in (borders.top, borders.right, borders.bottom, borders.left)
    )


def openTable(stem: str, table: str = "Table 1") -> pybers.Table:
    """Return one table of a document read from the test documents."""
    return pybers.open(findDocumentPath(stem)).sheet(1).table(table)


def testACellWithNoBorderReadsNoneOnEverySide() -> None:
    assert openTable("100b-lines").cell("G2").borders == CellBorders()


def testAnOuterSideIsStoredOnTheSelectedCellAlone() -> None:
    borders = openTable("100b-lines", "Positions Top").cell("A1").borders
    assert borders.left == CellBorder(gridline, None, prevails=True)
    assert borders.top == CellBorder(gridline, None, prevails=True)
    assert borders.right is None


def testAnInnerLineIsStoredOnBothFacingSides() -> None:
    borders = openTable("100b-lines", "Positions Top").cell("C1").borders
    assert borders.right == CellBorder(gridline, gridline, prevails=True)
    assert not borders.right.disagrees


def testTwoFacingStrokesThatDifferAreReported() -> None:
    right = openTable("63d-fill-border-base").cell("C3").borders.right
    assert right is not None
    assert isinstance(right.stroke, Stroke) and right.stroke.width == 3
    assert isinstance(right.neighborStroke, Stroke) and right.neighborStroke.width == 5
    assert right.disagrees


def testARowAddedAboveABorderMovesItBeforeAnySave() -> None:
    table = openTable("61-move-styles-base")
    before = table.cell("C3").borders
    table.rowAdd(2)
    assert table.cell("C4").borders == before
    assert isStrokeless(table.cell("C3").borders)


def testARemovedRowTakesItsBordersWithIt() -> None:
    table = openTable("61-move-styles-base")
    table.rowRemove(3)
    assert all(isStrokeless(cell.borders) for cell in table.gridIterate())


def testAMovedBlockCarriesItsBorders() -> None:
    table = openTable("61-move-styles-base")
    before = table.cell("C3").borders
    table.cellsMove(
        "C3", "G9", references=FormulaReferenceRelocation.PRESERVE_NAMED_CELL
    )
    assert table.cell("G9").borders == before
    assert isStrokeless(table.cell("C3").borders)


def testACopiedBlockDrawsItsBordersAtBoth() -> None:
    table = openTable("61-move-styles-base")
    before = table.cell("C3").borders
    table.cellsCopy(
        "C3", "G9", references=FormulaReferenceRelocation.PRESERVE_NAMED_CELL
    )
    assert table.cell("G9").borders == before == table.cell("C3").borders


def testBordersReadTheSameAfterASave(tmp_path: Path) -> None:
    document = pybers.open(findDocumentPath("61-move-styles-base"))
    table = document.sheet(1).table("Table 1")
    table.rowAdd(2)
    table.cellsCopy(
        "C4", "G9", references=FormulaReferenceRelocation.PRESERVE_NAMED_CELL
    )
    expected = {cell.address: cell.borders for cell in table.gridIterate()}
    target = tmp_path / "edited.numbers"
    document.save(target)
    reread = pybers.open(target).sheet(1).table("Table 1")
    assert {cell.address: cell.borders for cell in reread.gridIterate()} == expected


def testTwoTablesDifferingOnlyInABorderAreUnequal() -> None:
    bordered = pybers.create("en_US")
    bordered.sheet().tableAdd("Lines", rows=2, cols=2)
    plain = pybers.parseJsonForm(pybers.formatJsonForm(bordered))
    assert isinstance(plain, pybers.Document)
    bordered.cellBordersSet("::Lines::A1", pybers.CellBorderPosition.OUTER)
    for address in bordered.table("Lines").cells:
        plain.table("Lines").cell(address)
    assert bordered.table("Lines") != plain.table("Lines")
    assert pybers.parseJsonForm(pybers.formatJsonForm(bordered)) == bordered


def testARowAddedAtASeamNumbersSplitTakesNoBorder() -> None:
    table = openTable("57-borders-row-deleted", "Borders")
    table.rowAdd(3)
    right = table.cell("C3").borders.right
    assert right is None or right.stroke is None
    assert table.cell("C2").borders.right is not None
    assert table.cell("C4").borders.right is not None


def testARowAddedInsideOneRunContinuesIt() -> None:
    table = openTable("57-borders-row-deleted", "Borders")
    table.rowAdd(5)
    right = table.cell("C5").borders.right
    assert right is not None and right.stroke is not None
