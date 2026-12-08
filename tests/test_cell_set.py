# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
One cell set by its reference, the change reported, and a preview changing nothing.

Each test edits a copy of `20-formula-shapes`, whose `Table 2` is ten rows by five
columns and named on one sheet only, so `Table 2::B2` needs no sheet.
"""

from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import copyDocument
from pybers import CellKind


@pytest.fixture
def working(tmp_path: Path) -> Path:
    """Return a copy of the document, so a save never touches the fixture."""
    return copyDocument("20-formula-shapes", tmp_path)


def testAScriptSetsACellAndTheSaveKeepsIt(working: Path) -> None:
    document = pybers.open(working)
    document.cellSet("::Table 2::B2", Decimal("1250.00"))
    document.save()
    cell = pybers.open(working).table("Table 2").cell("B2")
    assert (cell.value, cell.kind) == (Decimal("1250.00"), CellKind.NUMBER)


def testTheChangeSaysWhatTheCellHeldAndHolds(working: Path) -> None:
    (change,) = pybers.open(working).cellSet("::Table 2::B2", "hello").changes
    assert str(change.reference) == "Sheet 1::Table 2::B2"
    assert (change.valueBefore, change.valueAfter) == (None, "hello")
    assert (change.kindBefore, change.kindAfter) == (CellKind.EMPTY, CellKind.TEXT)
    assert change.changed


def testAnIntIsWrittenAsThatExactNumber(working: Path) -> None:
    (change,) = pybers.open(working).cellSet("::Table 2::B2", 42).changes
    assert change.valueAfter == Decimal(42)
    assert isinstance(change.valueAfter, Decimal)


def testAFloatIsRejectedNamingTheDecimalMeant(working: Path) -> None:
    with pytest.raises(pybers.WriteError, match=r"Decimal\('0.1'\)"):
        pybers.open(working).cellSet("::Table 2::B2", 0.1)


def testAValueNoCellHoldsIsRejected(working: Path) -> None:
    with pytest.raises(pybers.WriteError, match="cannot hold a list"):
        pybers.open(working).cellSet("::Table 2::B2", [1])


def testSettingTheValueAlreadyThereChangesNothing(working: Path) -> None:
    document = pybers.open(working)
    document.cellSet("::Table 2::B2", Decimal("7"))
    assert not document.cellSet("::Table 2::B2", Decimal("7")).changed


def testOneNumberWrittenWithMoreDigitsIsAChange(working: Path) -> None:
    document = pybers.open(working)
    document.cellSet("::Table 2::B2", Decimal("7"))
    assert document.cellSet("::Table 2::B2", Decimal("7.0")).changed


def testAnAddressOutsideTheTableIsRejectedWithoutExtend(working: Path) -> None:
    with pytest.raises(pybers.ReferenceError, match="10 rows by 5 columns"):
        pybers.open(working).cellSet("::Table 2::G12", 1)


def testExtendGrowsTheTableToHoldTheAddress(working: Path) -> None:
    document = pybers.open(working)
    (change,) = document.cellSet("::Table 2::G12", 1, extend=True).changes
    table = document.table("Table 2")
    assert table is not None
    assert (change.rowsAdded, change.colsAdded) == (2, 2)
    assert (table.rowCount, table.colCount) == (12, 7)


def testARejectedValueLeavesTheTableUngrown(working: Path) -> None:
    document = pybers.open(working)
    with pytest.raises(pybers.WriteError):
        document.cellSet("::Table 2::G12", 0.5, extend=True)
    table = document.table("Table 2")
    assert table is not None
    assert (table.rowCount, table.colCount) == (10, 5)


def testACellAFormulaBacksIsSkippedSayingWhy(working: Path) -> None:
    document = pybers.open(working)
    changes = document.cellSet("Sheet 1::Table 1::A11", 1)
    assert changes.changes == ()
    assert [(each.place, each.reason) for each in changes.skipped] == [
        ("Sheet 1::Table 1::A11", "holds a formula"),
    ]
    assert document.sheet("Sheet 1").table("Table 1").cell("A11").formula is not None


def testAssigningAnIntToACellWritesThatExactNumber() -> None:
    cell = pybers.Table(name="Table 1", rowCount=2, colCount=2).cell("A1")
    cell.value = 42
    assert cell.value == Decimal(42)
    assert isinstance(cell.value, Decimal)


def testAssigningAFloatToACellIsRejectedAtOnce() -> None:
    cell = pybers.Table(name="Table 1", rowCount=2, colCount=2).cell("A1")
    with pytest.raises(pybers.WriteError, match=r"Decimal\('0.1'\)"):
        cell.value = 0.1  # type: ignore[assignment]
    assert cell.value is None


def testAssigningOverAFormulaIsRejectedAtOnce(working: Path) -> None:
    document = pybers.open(working)
    formulaCell = next(
        cell for _, _, cell in document.cellsIterate() if cell.formula is not None
    )
    cached = formulaCell.value
    with pytest.raises(pybers.WriteError, match="holds a formula"):
        formulaCell.value = 1
    assert formulaCell.value == cached
