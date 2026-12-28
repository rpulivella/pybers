# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A document read from its JSON form saves as a created document, or is rejected.

The created document holds what the form describes, and a rejection states what pybers
cannot create.
"""

import json
from decimal import Decimal
from pathlib import Path

import pytest

import pybers
from conftest import (
    allDocuments,
    findDocumentPath,
    openSharedDocument,
    writeSharedForm,
)
from pybers.absence import UNDETERMINED
from pybers.interchange import formatJsonForm, parseJsonForm
from pybers.style.cells import findOverrides
from pybers.table._form import CellForm, buildCellForm
from pybers.table._records import validateCellCreatable


def saveCreated(tmp_path: Path) -> Path:
    """Return a created document holding values and a formula across two sheets."""
    document = pybers.create("en_US")
    document.sheet(1).tableAdd("Inputs", 2, 2).cell("A1").value = Decimal("5")
    padded = pybers.CellStyle(padding=Decimal(6))
    document.cellSet("Sheet 1::Inputs::B2", cellStyle=padded)
    calc = document.sheetAdd("Second").tableAdd("Calc", 2, 2)
    calc.cell("A1").formulaText = "=Inputs::A1*2"
    calc.cell("B1").value = "text"
    path = tmp_path / "created.numbers"
    document.save(path)
    return path


def testADocumentFromItsJsonFormSavesAsTheFormDescribes(tmp_path: Path) -> None:
    text = formatJsonForm(pybers.open(saveCreated(tmp_path)))
    path = tmp_path / "from-json.numbers"

    document = parseJsonForm(text)
    assert isinstance(document, pybers.Document)
    document.save(path)

    assert formatJsonForm(pybers.open(path)) == text


def testAMeasurementSavedThroughItsJsonFormKeepsEveryCell(tmp_path: Path) -> None:
    source = pybers.open(findDocumentPath("20-formula-shapes"))
    path = tmp_path / "from-json.numbers"

    document = parseJsonForm(formatJsonForm(source))
    assert isinstance(document, pybers.Document)
    document.save(path)

    reopened = pybers.open(path)
    assert [sheet.name for sheet in reopened.sheets] == [
        sheet.name for sheet in source.sheets
    ]
    for sheet, original in zip(reopened.sheets, source.sheets, strict=True):
        for table, before in zip(sheet.tables, original.tables, strict=True):
            assert table.identifier == before.identifier
            written = {at: cell.formulaText for at, cell in table.cells.items()}
            assert written == {
                address: cell.formulaText for address, cell in before.cells.items()
                if cell.value is not None or cell.formula is not None
            }


def findCellLoss(
    held: CellForm, written: CellForm | None, inherited: pybers.CellStyle
) -> str | None:
    """Return what a cell lost on the way through its JSON form and a save, or None.

    A style is compared less what the rebuilt table gives the cell anyway, which a
    variation there cannot tell from the cell's own, as findings-06 measured.

    A formula's result and its format are Numbers' to calculate, and a format the
    model had yet to determine is not lost.
    """
    heldStyle = findOverrides(held.cellStyle, inherited)
    holds = (held.formulaText, held.value, held.presentation.format,
             held.presentation.control, heldStyle)
    if written is None:
        return None if holds == (None,) * len(holds) else "the cell"
    if held.formulaText != written.formulaText:
        return "its formula"
    if held.formulaText is None and (
        (held.kind, held.value) != (written.kind, written.value)
    ):
        return "its value"
    if held.presentation.control != written.presentation.control:
        return "its control"
    if heldStyle != findOverrides(written.cellStyle, inherited):
        return "its cell style"
    asked = held.presentation.format
    if held.formulaText is None and asked is not UNDETERMINED and (
        asked != written.presentation.format
    ):
        return "its format"
    return None


@pytest.mark.parametrize("path", allDocuments, ids=lambda path: path.stem)
def testEveryDocumentSavedThroughItsJsonFormKeepsEveryCellOrIsRejected(
    path: Path, tmp_path: Path
) -> None:
    source = openSharedDocument(path)
    document = parseJsonForm(writeSharedForm(path))
    assert isinstance(document, pybers.Document)
    saved = tmp_path / path.name
    try:
        document.save(saved)
    except pybers.WriteError as exc:
        assert "Nothing was written" in str(exc)
        assert not saved.exists()
        return
    written = pybers.open(saved)
    lost = [
        f"{sheet.name} / {table.name} / {address}: {loss}"
        for sheet, writtenSheet in zip(source.sheets, written.sheets, strict=True)
        for table, writtenTable in zip(sheet.tables, writtenSheet.tables, strict=True)
        for address, cell in table.cells.items()
        if (loss := findCellLoss(
            buildCellForm(cell),
            None if (other := writtenTable.cells.get(address)) is None
            else buildCellForm(other),
            writtenTable._cellStyleInheritedFind(address),
        )) is not None
    ]
    assert lost == []


def testADocumentHoldingAControlIsRejectedNamingTheCell(tmp_path: Path) -> None:
    source = pybers.open(findDocumentPath("81-control-formats"))
    document = parseJsonForm(formatJsonForm(source))
    assert isinstance(document, pybers.Document)
    path = tmp_path / "rejected.numbers"

    rejection = r"control, and creating it is not supported\. Nothing was written"
    with pytest.raises(pybers.WriteError, match=rejection):
        document.save(path)

    assert not path.exists()
    assert document._package is None
    assert all(sheet._identifier is None for sheet in document.sheets)


def findFixtureCell(stem: str, sheet: str, table: str, address: str) -> pybers.Cell:
    """Return one cell of a fixture or measurement."""
    return pybers.open(findDocumentPath(stem)).sheet(sheet).table(table).cell(address)


def testACellHoldingRichTextIsAccepted() -> None:
    cell = findFixtureCell("22c-merge-overpaints", "Sheet 1", "Table 1", "A3")

    validateCellCreatable(cell)


def testACellHoldingAnErrorAndNoFormulaIsRejected() -> None:
    cell = findFixtureCell("46-formula-rare-functions", "Sheet 1", "Table 1", "B10")

    with pytest.raises(pybers.WriteError, match="an error result with no formula"):
        validateCellCreatable(cell)


def testACellHoldingAFormatAndNoValueIsAccepted() -> None:
    cell = findFixtureCell("22c-merge-overpaints", "Sheet 1", "Table 1", "I5")

    validateCellCreatable(cell)


def testACellHoldingAFormatTheBuilderDoesNotWriteIsRejected() -> None:
    cell = findFixtureCell("68-series-kinds-base", "Sheet1", "Table 1", "A2")

    with pytest.raises(pybers.WriteError, match="holds a percent format"):
        validateCellCreatable(cell)


def testACellHoldingTheFormatTheBuilderWritesIsAccepted(tmp_path: Path) -> None:
    document = pybers.open(saveCreated(tmp_path))
    cell = document.sheet(1).table(1).cell("A1")

    validateCellCreatable(cell)


def testADocumentNamingNoRegionIsRejected(tmp_path: Path) -> None:
    document = pybers.Document(sheets=[pybers.Sheet(name="Only")])

    with pytest.raises(pybers.WriteError, match="has no language and region"):
        document.save(tmp_path / "rejected.numbers")


def testADocumentHoldingNoSheetIsRejected(tmp_path: Path) -> None:
    document = pybers.Document()
    document._localeSet("en_US")

    with pytest.raises(pybers.WriteError, match="requires at least one sheet"):
        document.save(tmp_path / "rejected.numbers")


def testATableWhoseFormOmitsItsIdentifierIsGivenOne(tmp_path: Path) -> None:
    document = pybers.create("en_US")
    document.sheet().tableAdd("Costs", 2, 2)
    tree = json.loads(formatJsonForm(document))
    del tree["document"]["sheets"][0]["tables"][0]["identifier"]
    read = parseJsonForm(json.dumps(tree))
    assert isinstance(read, pybers.Document)
    read.save(tmp_path / "saved.numbers")
    assert pybers.open(tmp_path / "saved.numbers").table("Costs").identifier


def testALineIsRejectedAsOnePybersCannotCreate(tmp_path: Path) -> None:
    document = parseJsonForm(
        formatJsonForm(pybers.open(findDocumentPath("44-line-ends")))
    )
    assert isinstance(document, pybers.Document)
    with pytest.raises(pybers.WriteError, match="Creating drawables other than tables"):
        document.save(tmp_path / "saved.numbers")
