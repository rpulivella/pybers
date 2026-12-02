# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A cell's printed form: its public fields, a private field shown under its public name.
"""

import re
from decimal import Decimal

import pybers
from conftest import findDocumentPath

privateField: re.Pattern[str] = re.compile(r"\b_\w+=")


def buildCell() -> pybers.Cell:
    """Return a cell holding a number, in a table of its own."""
    cell = pybers.Table(name="Q3", rowCount=3, colCount=3).cell("B2")
    cell.value = Decimal("42")
    return cell


def testAPrintedCellShowsItsValueByItsPublicName() -> None:
    assert re.search(r"\bvalue=Decimal\('42'\)", repr(buildCell()))


def testAPrintedCellShowsNoPrivateField() -> None:
    assert not privateField.search(repr(buildCell()))


def testAPrintedCellShowsItsAddressAndFormula() -> None:
    printed = repr(buildCell())
    assert "address=CellAddress(row=2, col=2)" in printed
    assert "formula=None" in printed


def testNoCellInADocumentPrintsAPrivateField() -> None:
    document = pybers.open(findDocumentPath("20-formula-shapes"))
    printed = [repr(cell) for _, _, cell in document.cellsIterate()]
    assert any("formula=Formula(" in line for line in printed)
    assert not [line for line in printed if privateField.search(line)]
