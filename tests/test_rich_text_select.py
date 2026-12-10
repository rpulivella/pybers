# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Selecting part of a cell's text by `:slice()` and `:text()`."""

import pytest

import pybers
from conftest import findDocumentPath, listRichTextLines, runShowCommand

chosen: str = "117c-rich-text-styles-chosen"


@pytest.fixture(scope="module")
def document() -> pybers.Document:
    """Return the measurement whose row 1 holds rich text with an astral character."""
    return pybers.open(findDocumentPath(chosen))


def selectSlices(document: pybers.Document, selector: str) -> list[str]:
    """Return each match of a selector as its text form."""
    return [str(each) for each in document.select(selector)]


@pytest.mark.parametrize("written", [
    "Q3::B4:slice(6:13)", "Q3::B4:slice(:-2)", 'Q3::B:text("Total")',
    'Q3::B[kind=text]:text("a, b) c" i)', 'Q3::B4:text("line\\A 2")',
])
def testASliceSelectorWritesAsItReads(written: str) -> None:
    assert str(pybers.Selector.parse(written)) == written


@pytest.mark.parametrize(("written", "fault"), [
    ("B4:slice(6:13)[kind=text]", "ends a group"),
    ("B4:text(ipsum)", "is not one quoted string"),
    ('B4:not(:text("a"))', r"inside `:not\(\)`"),
    ("B4:slice(x)", "is not a start and an end"),
    ('B4:text("")', "seeks no text"),
])
def testAMalformedSliceSelectorIsRejected(written: str, fault: str) -> None:
    with pytest.raises(pybers.SelectorError, match=fault):
        pybers.Selector.parse(written)


def testASliceCountsPythonCharactersPastAnAstralCharacter(
    document: pybers.Document,
) -> None:
    assert selectSlices(document, '::I1:text("ipsum")') == [
        "Sheet 1::Table 1::I1:slice(8:13)"
    ]


def testTextSelectsEachOccurrenceInEveryCellReached(
    document: pybers.Document,
) -> None:
    assert selectSlices(document, '::J1:text("Paragraph" i)') == [
        "Sheet 1::Table 1::J1:slice(21:30)", "Sheet 1::Table 1::J1:slice(37:46)"
    ]


def testTextMatchingNothingSelectsNothing(document: pybers.Document) -> None:
    assert selectSlices(document, '::1:text("absent")') == []


def testANegativeSliceCountsFromTheEndOfEachCellsText(
    document: pybers.Document,
) -> None:
    assert selectSlices(document, "::A1:slice(-5:)") == [
        "Sheet 1::Table 1::A1:slice(14:19)"
    ]


def testASliceReachingOutsideACellsTextIsRejected(document: pybers.Document) -> None:
    with pytest.raises(pybers.SelectionError, match="reaches outside the cell's text"):
        document.select("::I1:slice(6:30)")


def testASliceOfATableRatherThanItsCellsIsRejected(
    document: pybers.Document,
) -> None:
    with pytest.raises(pybers.SelectionError, match="selects tables rather than cells"):
        document.select('Sheet 1::Table 1:text("a")')


def testAPrintedSliceSelectsItself(document: pybers.Document) -> None:
    printed = selectSlices(document, '::J1:text("second")')
    assert selectSlices(document, printed[0]) == printed


def testShowPrintsASliceThenTheSpansItOverlaps() -> None:
    result = runShowCommand(findDocumentPath(chosen), "::I1:slice(4:10)")
    lines = listRichTextLines(result)
    assert lines[:lines.index("")] == [
        "▌Slices",
        'Text: "m \U0001F600 ip"   Slice: Sheet 1::Table 1::I1:slice(4:10)',
        "Rich text: 1 paragraph, 2 spans",
        'Paragraph: "Lorem \U0001F600 ipsum dolor"   '
        "Slice: Sheet 1::Table 1::I1:slice(0:19)   Paragraph style: Table Style 2",
        'Span: "Lorem "   Slice: Sheet 1::Table 1::I1:slice(0:6)   '
        "Character style: none",
        'Span: "\U0001F600 ipsum"   Slice: Sheet 1::Table 1::I1:slice(6:13)   '
        "Character style: Emphasis; font-weight: normal",
    ]


def testAValueWriteSkipsASliceRatherThanReplacingItsCell(
    document: pybers.Document,
) -> None:
    changes = document.cellSet("::I1:slice(0:3)", "5")
    assert [(each.place, each.reason) for each in changes.skipped] == [
        ("Sheet 1::Table 1::I1:slice(0:3)", "is a slice of a cell's text, not a cell")
    ]


def testAnEmptyTextSoughtIsRejected(document: pybers.Document) -> None:
    with pytest.raises(pybers.SelectorError, match="seeks no text"):
        document.select('::I1:text("")')
