# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A cell's value compared with any other, in the order Numbers sorts a column."""

import itertools
from decimal import Decimal

import pytest

import pybers
from conftest import findDocumentPath, openSharedDocument
from pybers import UNDETERMINED, CellAddress, CellOrder, CellOrderKind

lastKinds = {CellOrderKind.EMPTY, CellOrderKind.ERROR}
tableNames = (
    "Text heading", "Rich text heading", "Empty between", "Equal values", "Every kind",
    "Currencies", "Text", "Booleans", "Dates", "Durations",
)


def readOrder(cell: pybers.Cell | None) -> CellOrder:
    """Return a cell's order, a position holding no cell being empty."""
    order = pybers.CellOrderEmpty() if cell is None else cell.order
    assert order is not UNDETERMINED
    return order


def readRows(stem: str, sheet: str, name: str) -> list[tuple[int, CellOrder]]:
    """Return each row's place before the sort, from its label, and its value."""
    table = openSharedDocument(findDocumentPath(stem)).sheet(sheet).table(name)
    return [
        (int(str(table.cell(f"A{row}").value).partition(":")[0]),
         readOrder(table.cells.get(CellAddress(row, 2))))
        for row in range(1, table.rowCount + 1)
    ]


@pytest.mark.parametrize("name", tableNames)
def testSortedPlacesEveryRowWhereNumbersDoes(name: str) -> None:
    sorted_ = readRows("155b-sort-ascending", "Ascending", name)
    original = sorted(sorted_, key=lambda each: each[0])
    assert sorted(original, key=lambda each: each[1]) == sorted_


@pytest.mark.parametrize("name", tableNames)
def testDescendingKeepsEmptyCellsAndErrorsLast(name: str) -> None:
    descending = readRows("155c-sort-descending", "Descending", name)
    original = sorted(descending, key=lambda each: each[0])
    held = [each for each in original if each[1].orderKind not in lastKinds]
    last = [each for each in original if each[1].orderKind in lastKinds]
    assert descending == [
        *sorted(held, key=lambda each: each[1], reverse=True),
        *sorted(last, key=lambda each: each[1]),
    ]


def testEveryTwoValuesCompareOneWayAndNeverRaise() -> None:
    orders = [each for _, each in readRows("155b-sort-ascending", "Ascending",
                                           "Every kind")]
    for one, other in itertools.product(orders, repeat=2):
        assert [one < other, one == other, one > other].count(True) == 1


def testTwoCurrenciesCompareByAmountWhereTheAmountsThemselvesDoNot() -> None:
    table = pybers.Table(name="Costs", rowCount=2, colCount=1)
    table.cell("A1").value = pybers.CurrencyAmount(Decimal(5), "EUR")
    table.cell("A2").value = pybers.CurrencyAmount(Decimal(7), "USD")
    assert readOrder(table.cell("A1")) < readOrder(table.cell("A2"))


def testAFormulaNotYetCalculatedHasNoOrder() -> None:
    table = pybers.Table(name="Costs", rowCount=1, colCount=2)
    table.cell("A1").formulaText = "=1+1"
    assert table.cell("A1").order is UNDETERMINED
    assert table.cell("B1").order == pybers.CellOrderEmpty()
