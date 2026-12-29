# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The size text takes, compared with the height Numbers gave each row.

Numbers opened two documents pybers created, one case a row, and saved the height each
row needs: `138` holds fonts, sizes, breaks, spacing and mixed text, and `139` every
feature two fonts offer. A case whose font is not on this machine is skipped, as no
measurement of a font is kept here.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import ClassVar

import pytest
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.ttLib import newTable

import pybers
from conftest import findDocumentPath
from pybers import UNDETERMINED
from pybers._family import FamilyMember, validateFamily
from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence import readPackage
from pybers._persistence.index import ArchiveIndex
from pybers.dimensions import Dimensions, DimensionsContext
from pybers.format.controls import CellControlCheckbox, CellControlUnknown
from pybers.richtext.edits import buildPlainRichText
from pybers.style.typography import ParagraphStyleApplied, findDrawnFont
from pybers.table.dimensions import findCellHeight, findRowHeights
from pybers.typeface._substitution import GlyphTable, applySubstitutions

insets: Decimal = Decimal(8)


def listFittedHeights(stem: str) -> dict[tuple[str, int], tuple[int, float]]:
    """Return the column that decided each row's height and that height, in order."""
    path = findDocumentPath(stem)
    index = ArchiveIndex(readPackage(path))
    fitted: dict[tuple[str, int], tuple[int, float]] = {}
    for table in pybers.open(path).sheet().tables:
        assert table._identifier is not None
        info = index.identifierResolve(table._identifier, tst.TableInfoArchive)
        entries = info.layout_engine.width_height_cache.rows_fitting_entries
        for row, entry in enumerate(entries, start=1):
            fitted[table.name, row] = entry.fitting_index, entry.fitting_size
    return fitted


def listTextCases() -> list[tuple[str, str, int]]:
    """Return each row whose first cell holds text and decided its height."""
    cases: list[tuple[str, str, int]] = []
    for stem in ("138-text-dimensions", "139-cell-dimensions"):
        sheet = pybers.open(findDocumentPath(stem)).sheet()
        for (name, row), (column, _) in listFittedHeights(stem).items():
            table = sheet.table(name)
            if column == 0 and name != "Merged and hidden" and isinstance(
                table.cell(f"A{row}").value, str
            ):
                cases.append((stem, name, row))
    return cases


def measureCell(table: pybers.Table, address: str, width: Decimal | None) -> Dimensions:
    """Return the size a cell's text takes within a width."""
    cell = table.cell(address)
    assert isinstance(cell.value, str) and table.document is not None
    applied = cell.paragraphStyle or table.cellParagraphStyleInheritedFind(address)
    richText = cell.richText or buildPlainRichText(cell.value, applied)
    return richText.dimensionsComputed(
        DimensionsContext(table.document.styles, width, applied)
    )


@pytest.mark.parametrize(("stem", "name", "row"), listTextCases())
def testTextTakesTheHeightNumbersGaveIt(stem: str, name: str, row: int) -> None:
    table = pybers.open(findDocumentPath(stem)).sheet().table(name)
    shown = table.cellParagraphStyleComputed(f"A{row}")
    font = findDrawnFont(shown)
    width = table.trackStyleFind("A").width
    assert width is not None
    found = measureCell(table, f"A{row}", width - insets).height
    if found is UNDETERMINED:
        pytest.skip(f"pybers does not measure this case in {font}")
    _, needed = listFittedHeights(stem)[name, row]
    assert float(found + insets) == pytest.approx(needed, abs=0.01)


def testALineHeightOfOneThatNumbersSavedIsRead() -> None:
    saved = pybers.open(findDocumentPath("138-text-dimensions")).sheet()
    lineHeight = saved.table("90 points wide").cellParagraphStyleComputed("A2")
    assert lineHeight.lineHeight == pybers.TextLineHeight(
        pybers.TextLineHeightMode.LINES, Decimal(1)
    )


def buildContext(style: str, width: Decimal | None = None) -> DimensionsContext:
    """Return a context whose text follows a style, in a created document."""
    return DimensionsContext(
        pybers.create("en_US").styles, width,
        ParagraphStyleApplied("pybers-base", pybers.parseParagraphStyle(
            style, pybers.openTypefaces()
        )),
    )


def measureText(text: str, context: DimensionsContext) -> Dimensions:
    """Return the size plain text takes in a context."""
    assert context.paragraphStyle is not None
    return buildPlainRichText(text, context.paragraphStyle).dimensionsComputed(context)


@pytest.mark.parametrize("text", ["ارتفعت المبيعات", "Snow \N{GRINNING FACE}"])
def testAFixedLineHeightIsKnownWhateverTheTextOnOneLine(text: str) -> None:
    context = buildContext("font: ArialMT; font-size: 12pt; line-height: 20pt")
    if findDrawnFont(
        pybers.parseParagraphStyle("font: ArialMT", pybers.openTypefaces())
    ) is None:
        pytest.skip("Arial is not on this machine")
    found = measureText(text, context)
    plain = measureText("x", context)
    if plain.height is UNDETERMINED:
        pytest.skip("Arial's file is not on this machine")
    assert found == Dimensions(UNDETERMINED, plain.height)


def testAMissingFontLeavesEverySizeUndetermined() -> None:
    context = DimensionsContext(
        pybers.create("en_US").styles, None,
        ParagraphStyleApplied("pybers-base", pybers.ParagraphStyle(font="NoSuchFont")),
    )
    found = measureText("x", context)
    assert found == Dimensions(UNDETERMINED, UNDETERMINED)


def testAControlTakesOneLineOfItsText() -> None:
    context = buildContext("font-size: 30pt", Decimal(20))
    line = measureText("", context)
    assert CellControlCheckbox().dimensionsComputed(context) == line
    unknown = CellControlUnknown(99).dimensionsComputed(context)
    assert unknown == Dimensions(UNDETERMINED, UNDETERMINED)


def testAMergeBelowARowOfUnknownHeightIsUnknown() -> None:
    document = pybers.create("en_US")
    table = document.sheet().tableAdd("Merged", 3, 2)
    table.cell("A1").value = "word " * 40
    # Wrapped Arabic needs a shaper, so row 1 is unknown whatever its fonts.
    table.cell("B1").value = "ارتفعت المبيعات في الربع الأخير من العام بشكل ملحوظ"
    document.cellStyleUpdate(
        "::Merged::A1:B1", pybers.CellStyle(textWrap=pybers.CellStyleTextWrap.WRAP)
    )
    table.mergeAdd("A1:A2")
    assert [table.trackStyleComputed(row).height for row in ("1", "2")] == [
        pybers.AUTO, pybers.AUTO,
    ]


def testOneRowMeasuresOnlyTheRowsItsMergesReach(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    table = pybers.create("en_US").sheet().tableAdd("Chained", 9, 2)
    table.mergeAdd("A3:A5")
    table.mergeAdd("B5:B7")
    whole = findRowHeights(table)
    measured: set[int] = set()

    def countRow(
        table: pybers.Table, where: pybers.CellAddress, right: int,
        held: dict[object, Decimal | UNDETERMINED],
    ) -> Decimal | UNDETERMINED:
        measured.add(where.row)
        return findCellHeight(table, where, right, held)

    monkeypatch.setattr("pybers.table.dimensions.findCellHeight", countRow)
    for row, reached in ((1, {1}), (5, {3, 4, 5}), (7, {3, 4, 5, 6, 7})):
        measured.clear()
        identity = table._rowIdentities[row - 1]
        assert findRowHeights(table, only=row)[identity] == whole[identity]
        assert measured == reached


def testARuleReachingPastAShortenedRunSubstitutesNothing() -> None:
    builder = FontBuilder(1000)
    builder.setupGlyphOrder([".notdef", "f", "i", "f_i", "dotless"])
    # The ligature takes the place the rule's second lookup substitutes.
    addOpenTypeFeaturesFromString(builder.font, """
        lookup joined { sub f i by f_i; } joined;
        lookup plain { sub i by dotless; } plain;
        feature calt { sub f' lookup joined i' lookup plain; } calt;
    """)
    # Read from its bytes, as a font file's table is.
    stored = builder.font["GSUB"].compile(builder.font)
    builder.font["GSUB"] = newTable("GSUB")
    builder.font["GSUB"].decompile(stored, builder.font)
    drawn = applySubstitutions(
        GlyphTable(builder.font), frozenset({"calt"}), [(0, "f"), (1, "i")]
    )
    assert drawn == [(0, "f_i")]


def testAFamilyMemberLeavingAMethodAbstractStopsTheImport() -> None:
    class PartType(StrEnum):
        SPINNER = "spinner"

    class PartBase(FamilyMember, ABC):
        __slots__ = ()
        partType: ClassVar[PartType]

        @abstractmethod
        def dimensionsComputed(self, context: DimensionsContext) -> Dimensions: ...

    @dataclass(frozen=True, slots=True)
    class PartSpinner(PartBase):
        partType: ClassVar[PartType] = PartType.SPINNER

    type Part = PartSpinner
    with pytest.raises(TypeError, match=r"PartSpinner leaves .*dimensionsComputed"):
        validateFamily(PartBase, Part, "partType")
