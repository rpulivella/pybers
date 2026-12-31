# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The size text takes where a rule decides it, whatever Numbers drew.

`test_row_heights.py` compares each row with Numbers, and this file holds the rest: an
unknown font, a control, a merge, and a font's own substitutions.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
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
from pybers.dimensions import Dimensions, DimensionsContext
from pybers.format.controls import CellControlCheckbox, CellControlUnknown
from pybers.richtext.edits import buildPlainRichText
from pybers.style.typography import ParagraphStyleApplied
from pybers.table.dimensions import findCellHeight, findRowHeights
from pybers.typeface import typefaces
from pybers.typeface._substitution import GlyphTable, applySubstitutions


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
    context = buildContext(
        "font: FiraSans-Regular; font-size: 12pt; line-height: 20pt"
    )
    plain = measureText("x", context)
    assert plain.height is not UNDETERMINED
    assert measureText(text, context) == Dimensions(UNDETERMINED, plain.height)


def testABoldFlagIsMeasuredInTheFontTheMachineNamesAndUnknownWithoutOne(
    monkeypatch: pytest.MonkeyPatch, withoutFonts: None
) -> None:
    light = buildContext("font: FiraSans-Light")
    assert light.paragraphStyle is not None
    bold = replace(light, paragraphStyle=ParagraphStyleApplied(
        "pybers-base", pybers.ParagraphStyle(
            font="FiraSans-Light", fontWeight=pybers.TypefaceWeight.BOLD
        )
    ))
    assert measureText("Lorem", bold) == Dimensions(UNDETERMINED, UNDETERMINED)
    monkeypatch.setattr(
        typefaces, "findMachineTraitFont", lambda *traits: "FiraSans-Bold"
    )
    typefaces.findTraitFont.cache_clear()
    drawn = measureText("Lorem", bold).width
    assert drawn == measureText("Lorem", buildContext("font: FiraSans-Bold")).width
    assert drawn != measureText("Lorem", light).width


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
