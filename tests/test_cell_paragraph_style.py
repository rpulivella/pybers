# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A cell's paragraph style read from what Numbers stored, and what its text shows.
"""

from decimal import Decimal

import pytest

import pybers
from conftest import findDocumentPath, openSharedDocument
from pybers import (
    Color,
    ParagraphStyle,
    ParagraphStyleApplied,
    TextAlign,
    TextStyleError,
    TypefaceSlant,
    TypefaceWeight,
)


def readNamedStylesTable() -> pybers.Table:
    """Return the table of `32-named-styles`, one named style or variation per cell."""
    return openSharedDocument(findDocumentPath("32-named-styles")).table()


def testACellInANamedStyleReportsItWithNoVariation() -> None:
    assert readNamedStylesTable().cell("A1").paragraphStyle == (
        ParagraphStyleApplied("Heading")
    )


def testACellFormattedOverANamedStyleReportsWhatItOverrides() -> None:
    applied = readNamedStylesTable().cell("J1").paragraphStyle
    assert applied == ParagraphStyleApplied("Body", ParagraphStyle(
        font="HelveticaNeue-Bold", fontWeight=TypefaceWeight.BOLD, fontSize=18,
    ))


def testACellWithNoParagraphStyleOfItsOwnReadsAsNone() -> None:
    table = openSharedDocument(findDocumentPath("98b-cell-box-styles")).table()
    assert table.cell("A1").paragraphStyle is None


def testCellsReachingOneVariationReceiveOneObject() -> None:
    table = readNamedStylesTable()
    assert table.cell("J1").paragraphStyle is table.cell("K1").paragraphStyle


def testCellsReachingOneNamedStyleReceiveOneObject() -> None:
    table = readNamedStylesTable()
    assert table.cell("C1").paragraphStyle is table.cell("D1").paragraphStyle


def testEachSectionReportsTheParagraphStyleItsCellsFollow() -> None:
    style = readNamedStylesTable().tableStyle
    assert (style.bodyParagraphStyle, style.headerRowsParagraphStyle) == (
        ParagraphStyleApplied("Table Style 2"), ParagraphStyleApplied("Table Style 1"),
    )


def testAComputedStyleTakesTheVariationOverItsNamedStyle() -> None:
    computed = readNamedStylesTable().cellParagraphStyleComputed("H1")
    assert (computed.textColor, computed.fontSize, computed.fontWeight) == (
        Color.parse("color(srgb 0.0011307648 0.30124688 0.50000006 / 1)"),
        Decimal(18), TypefaceWeight.BOLD,
    )


def testAComputedStyleKeepsAFlagTheVariationsFontInherits() -> None:
    computed = readNamedStylesTable().cellParagraphStyleComputed("J1")
    assert (computed.font, computed.fontSlant) == (
        "HelveticaNeue-Bold", TypefaceSlant.NORMAL
    )


def testACellWithNoStyleOfItsOwnComputesItsSectionsStyle() -> None:
    document = openSharedDocument(findDocumentPath("98b-cell-box-styles"))
    body = next(
        each for each in document.styles.paragraphStyles
        if each.name == "Table Style 2"
    )
    assert document.table().cellParagraphStyleComputed("A1") == body.properties


def testATableOutsideADocumentRefusesToComputeAParagraphStyle() -> None:
    table = pybers.Table(name="Loose", rowCount=1, colCount=1)
    with pytest.raises(TextStyleError, match="belongs to no document"):
        table.cellParagraphStyleComputed("A1")


@pytest.mark.parametrize("text", [
    "Heading", "Heading; font-weight: bold; text-align: center",
    '"Body; Two: Lorem"; font-size: 12pt', '"none"',
])
def testAParagraphStyleTextReadsBackAsItWasWritten(text: str) -> None:
    parsed = pybers.parseParagraphStyleApplied(text)
    assert isinstance(parsed, ParagraphStyleApplied)
    assert pybers.formatParagraphStyleApplied(parsed) == text


def testDeclarationsAloneAreAVariationWithNoName() -> None:
    assert pybers.parseParagraphStyleApplied("text-align: center") == ParagraphStyle(
        textAlign=TextAlign.CENTER
    )


def testNoneIsNoParagraphStyleOfTheCellsOwn() -> None:
    assert pybers.parseParagraphStyleApplied("none") is None


@pytest.mark.parametrize(("text", "reason"), [
    ('"Lorem; font-size: 12pt', "one quoted string"),
    ('""', "names no style"),
    ("Heading; text-colr: red", "text-colr"),
])
def testAParagraphStyleTextThatSpecifiesNoStyleIsRefused(
    text: str, reason: str
) -> None:
    with pytest.raises(TextStyleError, match=reason):
        pybers.parseParagraphStyleApplied(text)
