# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Which formulas hold a value Numbers has still to calculate, after each edit."""

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import allDocuments, findDocumentPath, openSharedDocument
from pybers.formula.nodes import FormulaFunctionCall
from pybers.table.calculation import findUncalculatedCells, volatileFunctions

base: str = "20-formula-shapes"


def listUncalculated(table: pybers.Table) -> list[str]:
    return sorted(str(each) for each in findUncalculatedCells(table))


def openTable(stem: str = base) -> pybers.Table:
    return pybers.open(findDocumentPath(stem)).sheet("Sheet 1").table("Table 1")


@pytest.mark.parametrize("path", [
    path for path in allDocuments if "probe" not in path.stem
    and path.stem != "157-value-text-de"
], ids=lambda path: path.stem)
def testNumbersLeavesNothingToCalculateButWhatChangesByItself(path: Path) -> None:
    for sheet in openSharedDocument(path).sheets:
        for table in sheet.tables:
            for address in findUncalculatedCells(table):
                formula = table.cells[address].formula
                assert formula is not None
                assert any(
                    isinstance(node.content, FormulaFunctionCall)
                    and node.content.index in volatileFunctions
                    for node in formula.nodes
                ), f"{table.name}::{address}"


def testAnEditReachesEveryFormulaReadingItThroughOthersAndOtherTables() -> None:
    table = openTable()
    table.cell("A1").value = Decimal(1000)
    formulas = {
        address: cell.formulaText for address, cell in table.cells.items()
        if cell.formula is not None
    }
    found = findUncalculatedCells(table)
    # E11 reads A11, which reads A1, and G11 and H11 read other tables alone.
    assert {str(each) for each in found} == {
        str(address) for address in formulas if str(address) not in {"G11", "H11"}
    }


def testAnEditInAnotherTableReachesTheFormulaReadingIt() -> None:
    table = openTable()
    assert table.document is not None
    table.document.sheet("Sheet 1").table("Table 2").cell("A1").value = Decimal(7)
    assert listUncalculated(table) == ["G11"]


def testAnEditNoFormulaReadsLeavesEveryValueKnown() -> None:
    table = openTable()
    table.cell("H1").value = "a note"
    assert listUncalculated(table) == []


def testAValuePutBackIsKnownAgain() -> None:
    table = openTable()
    held = table.cell("A1").value
    table.cell("A1").value = Decimal(1000)
    assert listUncalculated(table)
    table.cell("A1").value = held
    assert listUncalculated(table) == []


def removeRow(table: pybers.Table) -> None:
    table.rowRemove(1)


def removeColumn(table: pybers.Table) -> None:
    table.columnRemove("A")


def moveCell(table: pybers.Table) -> None:
    keep = pybers.FormulaReferenceRelocation.PRESERVE_RELATIVE_POSITION
    table.cellsMove("A1", "H1", references=keep)


@pytest.mark.parametrize("edit", [removeRow, removeColumn, moveCell])
def testACellMovedOrRemovedLeavesWhatReadItUnknown(
    edit: Callable[[pybers.Table], None]
) -> None:
    """`F11` reads the whole of column A, which no edit rewrites."""
    table = openTable()
    edit(table)
    unknown = findUncalculatedCells(table)
    reading = {
        address for address, cell in table.cells.items() if cell.formula is not None
        and "::" not in str(cell.formulaText)
    }
    assert reading <= unknown


def testASavedEditStillAwaitsNumbersInTheModelAndInItsFile(tmp_path: Path) -> None:
    table = openTable()
    table.cell("A1").value = Decimal(1000)
    before = listUncalculated(table)
    assert table.document is not None
    table.document.save(tmp_path / "edited.numbers")
    reopened = pybers.open(tmp_path / "edited.numbers")
    assert listUncalculated(table) == before
    assert listUncalculated(reopened.sheet("Sheet 1").table("Table 1")) == before


def testAFormulaGivenToACellAwaitsNumbersThoughItKeepsAValue() -> None:
    table = openTable()
    table.cell("A11").formulaText = "=A1*2"
    assert table.cell("A11").value is not None
    assert "A11" in listUncalculated(table)


def testADocumentRebuiltFromJsonKeepsItsCalculatedValues() -> None:
    source = openSharedDocument(findDocumentPath(base))
    rebuilt = pybers.parseJsonForm(pybers.formatJsonForm(source))
    assert isinstance(rebuilt, pybers.Document)
    assert listUncalculated(rebuilt.sheet("Sheet 1").table("Table 1")) == []
