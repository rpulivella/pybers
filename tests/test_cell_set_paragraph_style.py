# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Styling a cell's text: a named paragraph style applied, its properties overridden.
"""

from decimal import Decimal
from pathlib import Path

import pytest
from test_cell_set_style import createTable as createEmptyTable
from test_cell_set_style import saveAndReopen
from test_writer import listArchiveDifferences, readCellRecord

import pybers
from conftest import copyDocument, findDocumentPath
from pybers import (
    CellFormatNumber,
    CellStyle,
    Color,
    ParagraphStyle,
    ParagraphStyleApplied,
    ParagraphStyleProperty,
    TableStyleError,
    TextAlign,
    TypefaceSlant,
    TypefaceWeight,
    WriteError,
)
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import readPackage
from pybers._persistence.cells import findSlotValue, paragraphStyleSlot
from pybers._persistence.index import ArchiveIndex
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId

cells: str = "Sheet 1::T::A1:B2"
bold: ParagraphStyle = ParagraphStyle(fontWeight=TypefaceWeight.BOLD)
centered: ParagraphStyle = ParagraphStyle(textAlign=TextAlign.CENTER)
boldCentered: ParagraphStyle = ParagraphStyle(
    fontWeight=TypefaceWeight.BOLD, textAlign=TextAlign.CENTER
)


def createTable(tmp_path: Path) -> tuple[pybers.Document, Path]:
    """Return a created table `T` holding text and a style `Lorem`, and its path."""
    document, path = createEmptyTable(tmp_path)
    document.cellSet("Sheet 1::T::A1:B2, Sheet 1::T::C3", "Lorem ipsum")
    document.paragraphStyleAdd(
        "Lorem", ParagraphStyle(fontSize=20), source="pybers-base"
    )
    return document, path


def readStyles(table: pybers.Table, addresses: str = "A1 B1 A2 B2") -> set[object]:
    """Return every distinct paragraph style the cells named hold."""
    return {table.cell(each).paragraphStyle for each in addresses.split()}


def testANamedStyleAppliedToARangeReadsBackOnEveryCell(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    assert document.cellSet(cells, paragraphStyle="Lorem").changed
    assert readStyles(saveAndReopen(document, path)) == {
        ParagraphStyleApplied("Lorem")
    }


def testANamedStyleWithAVariationReadsBackAsBoth(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied("Lorem", centered))
    assert readStyles(saveAndReopen(document, path)) == {
        ParagraphStyleApplied("Lorem", centered)
    }


def testAVariationAloneOverridesTheSectionsStyle(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=centered)
    assert readStyles(saveAndReopen(document, path)) == {
        ParagraphStyleApplied("pybers-base", centered)
    }


def testNoneRemovesTheCellsOwnParagraphStyle(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle="Lorem")
    document.save(path)
    document = pybers.open(path)
    document.cellSet(cells, paragraphStyle=None)
    assert readStyles(saveAndReopen(document, path)) == {None}


def testAMergedBlockTakesTheParagraphStyleOnce(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    table = document.sheets[0].tables[0]
    table.mergeAdd("A1:B2")
    changes = document.cellSet(cells, paragraphStyle="Lorem")
    assert [str(each.reference) for each in changes.changes] == ["Sheet 1::T::A1"]
    assert saveAndReopen(document, path).cell("A1").paragraphStyle == (
        ParagraphStyleApplied("Lorem")
    )


def testANameTheDocumentDoesNotHoldIsRejectedWithNothingWritten(
    tmp_path: Path,
) -> None:
    document, _ = createTable(tmp_path)
    rejected = "'Ipsum' is not a named paragraph style.*Nothing was written"
    with pytest.raises(WriteError, match=rejected) as raised:
        document.cellSet(cells, paragraphStyle="Ipsum")
    assert "Lorem" in raised.value.choices and raised.value.choicesInDocument
    assert readStyles(document.sheets[0].tables[0]) == {None}


def testSomethingOtherThanAParagraphStyleIsRejected(tmp_path: Path) -> None:
    document, _ = createTable(tmp_path)
    with pytest.raises(WriteError, match="A CellStyle is not a paragraph style"):
        document.cellSet(cells, paragraphStyle=CellStyle())  # type: ignore[arg-type]


def testAnUpdateOverridesEachStatedPropertyAndKeepsTheRest(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied("Lorem", centered))
    document.cellParagraphStyleUpdate(cells, bold)
    assert readStyles(saveAndReopen(document, path)) == {
        ParagraphStyleApplied("Lorem", boldCentered)
    }


def testAnUpdateOfACellWithNoStyleOverridesItsSectionsStyle(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellParagraphStyleUpdate(cells, bold)
    assert readStyles(saveAndReopen(document, path)) == {
        ParagraphStyleApplied("pybers-base", bold)
    }


def testAnOverriddenPropertyStopsFollowingTheNamedStyleAndOthersDoNot(
    tmp_path: Path,
) -> None:
    document, _ = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied("Lorem", centered))
    document.paragraphStyleUpdate(
        "Lorem", ParagraphStyle(fontSize=24, textAlign=TextAlign.RIGHT)
    )
    computed = document.sheets[0].tables[0].cellParagraphStyleComputed("A1")
    assert (computed.fontSize, computed.textAlign) == (Decimal(24), TextAlign.CENTER)


def testAnUpdateStatingNothingIsRejected(tmp_path: Path) -> None:
    document, _ = createTable(tmp_path)
    with pytest.raises(WriteError, match="states no property"):
        document.cellParagraphStyleUpdate(cells, ParagraphStyle())


def testARemovedPropertyFollowsTheNamedStyleAgain(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied(
        "Lorem", boldCentered
    ))
    document.cellParagraphStylePropertyRemove(cells, ParagraphStyleProperty.TEXT_ALIGN)
    assert readStyles(saveAndReopen(document, path)) == {
        ParagraphStyleApplied("Lorem", bold)
    }


def testRemovingTheLastOverrideLeavesTheNamedStyleAlone(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied("Lorem", centered))
    document.cellParagraphStylePropertyRemove(cells, ParagraphStyleProperty.TEXT_ALIGN)
    assert readStyles(saveAndReopen(document, path)) == {
        ParagraphStyleApplied("Lorem")
    }


def testRemovingAPropertyOfNoVariationChangesNothing(tmp_path: Path) -> None:
    document, _ = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle="Lorem")
    assert not document.cellParagraphStylePropertyRemove(
        cells, ParagraphStyleProperty.FONT_SIZE
    ).changed


def testAPropertyRemovalOfAnotherKindIsRejected(tmp_path: Path) -> None:
    document, _ = createTable(tmp_path)
    with pytest.raises(WriteError, match="is text, not a ParagraphStyleProperty"):
        document.cellParagraphStylePropertyRemove(cells, "font-size")  # type: ignore[arg-type]


def readParagraphKeys(path: Path, addresses: str) -> set[int | None]:
    """Return every distinct paragraph style key the records named hold."""
    return {
        findSlotValue(readCellRecord(path, each, "T"), paragraphStyleSlot)
        for each in addresses.split()
    }


def testCellsFormattedAlikeShareOneStoredVariation(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied("Lorem", centered))
    document.cellParagraphStyleUpdate("Sheet 1::T::C3", centered)
    document.cellSet("Sheet 1::T::C3", paragraphStyle="Lorem")
    document.cellParagraphStyleUpdate("Sheet 1::T::C3", centered)
    document.save(path)
    assert len(readParagraphKeys(path, "A1 B1 A2 B2 C3")) == 1


def countParagraphVariations(path: Path) -> int:
    """Return how many paragraph style variations a document's archives hold."""
    index = ArchiveIndex(readPackage(path))
    paragraphType = findArchiveTypeId(tswp.ParagraphStyleArchive)
    return sum(
        index.identifierResolve(identifier, tswp.ParagraphStyleArchive)
        .super.is_variation
        for identifier, stored in index.byIdentifier.items()
        if readArchiveTypeId(stored) == paragraphType
    )


def testAVariationSeveralCellsShareIsNeverEditedInPlace(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied("Lorem", centered))
    document.save(path)
    document = pybers.open(path)
    document.cellParagraphStyleUpdate("Sheet 1::T::A1", bold)
    table = saveAndReopen(document, path)
    assert readStyles(table, "B1 A2 B2") == {ParagraphStyleApplied("Lorem", centered)}
    assert table.cell("A1").paragraphStyle == ParagraphStyleApplied(
        "Lorem", boldCentered
    )


def testACellHoldingRichTextGivesEveryParagraphTheStyle(tmp_path: Path) -> None:
    working = copyDocument("02-text-rich", tmp_path)
    document = pybers.open(working)
    document.cellSet("::Table 1::A1", paragraphStyle="Body")
    document.save()
    richText = pybers.open(working).table().cell("A1").richText
    assert richText is not None
    assert {each.paragraphStyle.name for each in richText.paragraphs} == {"Body"}


def testWhatACellShowsAlreadyChangesAndWritesNothing(tmp_path: Path) -> None:
    working = copyDocument("32-named-styles", tmp_path)
    before = readPackage(working)
    document = pybers.open(working)
    for selector, paragraphStyle in (
        ("::Table 1::A1", "Heading"),
        ("::Table 1::J1", ParagraphStyleApplied("Body", ParagraphStyle(
            font="HelveticaNeue-Bold", fontWeight=TypefaceWeight.BOLD, fontSize=18,
        ))),
        ("::Table 1::N2", ParagraphStyleApplied(
            "Table Style 2", ParagraphStyle(textAlign=TextAlign.LEFT)
        )),
    ):
        assert not document.cellSet(selector, paragraphStyle=paragraphStyle).changed
    document.save()
    assert listArchiveDifferences(before, readPackage(working)) == []


def testAPropertyEqualToTheNamedStylesIsNoOverride(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied(
        "Lorem", ParagraphStyle(fontSize=20)
    ))
    assert readStyles(saveAndReopen(document, path)) == {
        ParagraphStyleApplied("Lorem")
    }


def testAParagraphStyleBesideAValueAndAFormatSetsAllThree(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(
        "Sheet 1::T::D4", Decimal("12.5"), format=CellFormatNumber(),
        paragraphStyle="Lorem",
    )
    cell = saveAndReopen(document, path).cell("D4")
    assert (cell.value, cell.presentation.format, cell.paragraphStyle) == (
        Decimal("12.5"), CellFormatNumber(), ParagraphStyleApplied("Lorem"),
    )


def testAParagraphStyleLeavesTheValueFormatAndCellStyleAsTheyWere(
    tmp_path: Path,
) -> None:
    yellow = Color.parse("#ffd60aff")
    working = copyDocument("98b-cell-box-styles", tmp_path)
    document = pybers.open(working)
    document.cellSet("::Table 1::B1", paragraphStyle="Body")
    document.save()
    cell = pybers.open(working).table().cell("B1")
    assert (cell.value, cell.cellStyle, cell.paragraphStyle) == (
        Decimal(1), CellStyle(background=yellow), ParagraphStyleApplied("Body"),
    )


def testASectionNamingNoStyleTheDocumentHoldsIsRejected(tmp_path: Path) -> None:
    document, _ = createTable(tmp_path)
    with pytest.raises(TableStyleError, match="'Ipsum' is not a named paragraph style"):
        document.sheets[0].tables[0].tableStyleSet(
            bodyParagraphStyle=ParagraphStyleApplied("Ipsum")
        )


def testASectionsParagraphStyleReadsBackAfterASave(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.sheets[0].tables[0].tableStyleSet(
        headerRowsParagraphStyle=ParagraphStyleApplied("Lorem", centered)
    )
    assert saveAndReopen(document, path).tableStyle.headerRowsParagraphStyle == (
        ParagraphStyleApplied("Lorem", centered)
    )


def testACallersBareFontGainsBothFlagsSoNoInheritedFlagOverrulesIt(
    tmp_path: Path,
) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied(
        "Lorem", ParagraphStyle(font="AvenirNext-DemiBold")
    ))
    variation = saveAndReopen(document, path).cell("A1").paragraphStyle
    assert variation is not None and variation.variation is not None
    assert (variation.variation.fontWeight, variation.variation.fontSlant) == (
        TypefaceWeight.BOLD, TypefaceSlant.NORMAL
    )


def testACallersFlagContradictingItsBareFontIsRejected(tmp_path: Path) -> None:
    document, _ = createTable(tmp_path)
    with pytest.raises(WriteError, match="contradicts the font.*Nothing was written"):
        document.cellParagraphStyleUpdate(cells, ParagraphStyle(
            font="AvenirNext-Regular", fontWeight=TypefaceWeight.BOLD
        ))


def testAVariationNumbersWroteKeepsTheFlagsItStated(tmp_path: Path) -> None:
    working = copyDocument("108-font-optical-width-variable", tmp_path)
    document = pybers.open(working)
    held = {
        each.address: each.paragraphStyle for _, _, each in document.cellsIterate()
        if each.paragraphStyle is not None
    }
    rebuilt = pybers.parseJsonForm(pybers.formatJsonForm(document))
    assert isinstance(rebuilt, pybers.Document)
    rebuilt.save(tmp_path / "rebuilt.numbers")
    reread = pybers.open(tmp_path / "rebuilt.numbers")
    assert {
        each.address: each.paragraphStyle for _, _, each in reread.cellsIterate()
        if each.paragraphStyle is not None
    } == held


def testARenamedStylesCellsFollowItUnderItsNewName(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied("Lorem", centered))
    document.save(path)
    document = pybers.open(path)
    document.paragraphStyleRename("Lorem", "Ipsum")
    assert document.sheets[0].tables[0].cell("A1").paragraphStyle == (
        ParagraphStyleApplied("Ipsum", centered)
    )
    assert readStyles(saveAndReopen(document, path)) == {
        ParagraphStyleApplied("Ipsum", centered)
    }


def testARenameReachesASectionAndACellSetInTheSameSession(tmp_path: Path) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle="Lorem")
    table = document.sheets[0].tables[0]
    table.tableStyleSet(bodyParagraphStyle=ParagraphStyleApplied("Lorem"))
    document.paragraphStyleRename("Lorem", "Ipsum")
    reread = saveAndReopen(document, path)
    assert readStyles(reread) == {ParagraphStyleApplied("Ipsum")}
    assert reread.tableStyle.bodyParagraphStyle == ParagraphStyleApplied("Ipsum")


def testAStyleACellTookThisSessionIsRejectedRemovalWithoutAReplacement(
    tmp_path: Path,
) -> None:
    document, _ = createTable(tmp_path)
    document.cellSet("Sheet 1::T::B2", paragraphStyle="Lorem")
    with pytest.raises(WriteError, match="'Lorem' is used by.*B2"):
        document.paragraphStyleRemove("Lorem")


def testARemovedStylesCellsTakeTheReplacementKeepingTheirVariation(
    tmp_path: Path,
) -> None:
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied("Lorem", centered))
    document.paragraphStyleRemove("Lorem", replacement="pybers-base")
    assert readStyles(saveAndReopen(document, path)) == {
        ParagraphStyleApplied("pybers-base", centered)
    }


def testTheDependentsOfAStyleIncludeCellsSetThisSession(tmp_path: Path) -> None:
    document, _ = createTable(tmp_path)
    document.cellSet("Sheet 1::T::B2", paragraphStyle="Lorem")
    dependents = document.dependentsFind(
        pybers.NamedStyleReference(pybers.NamedStyleKind.PARAGRAPH, "Lorem")
    )
    assert [str(each.reference) for each in dependents] == ["Sheet 1::T::B2"]


def testANamedStyleAppliedClearsTheCellsOverridesAsNumbersDoes(
    tmp_path: Path,
) -> None:
    measured = pybers.open(
        findDocumentPath("111b-cell-paragraph-style-applied")
    ).table()
    assert measured.cell("D1").paragraphStyle == ParagraphStyleApplied("Heading")
    document, path = createTable(tmp_path)
    document.cellSet(cells, paragraphStyle=ParagraphStyleApplied("Lorem", boldCentered))
    document.cellSet(cells, paragraphStyle="Lorem")
    assert readStyles(saveAndReopen(document, path)) == {ParagraphStyleApplied("Lorem")}
