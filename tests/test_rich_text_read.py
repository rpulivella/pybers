# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A cell's rich text as pybers reads it: its paragraphs, its spans and their styles."""

import json

import pytest

import pybers
from conftest import (
    findDocumentPath,
    findLines,
    listRichTextLines,
    runShowCommand,
)

styled: str = "117b-rich-text-styled"
chosen: str = "117c-rich-text-styles-chosen"
collapsed: str = "118b-rich-text-collapsed"


def readRichCell(stem: str, address: str) -> tuple[str, pybers.RichText]:
    """Return a measured cell's text and its rich text, which it must hold."""
    cell = pybers.open(findDocumentPath(stem)).table("Table 1").cell(address)
    assert isinstance(cell.value, str) and cell.richText is not None
    return cell.value, cell.richText


def listSpans(stem: str, address: str) -> list[pybers.RichTextSpan]:
    """Return every span of a measured cell, paragraph after paragraph."""
    _, richText = readRichCell(stem, address)
    return [span for paragraph in richText.paragraphs for span in paragraph.spans]


def testASpanAfterAnAstralCharacterCountsPythonCharacters() -> None:
    _, richText = readRichCell(styled, "A1")
    assert [each.text for each in listSpans(styled, "A1")] == [
        "Lorem ", "\U0001F600 ipsum", " dolor"
    ]
    assert pybers.findSpanSlices(richText.paragraphs[0], 0)[1][1] == slice(6, 13)


def testAnUnformattedSpanFollowsItsParagraph() -> None:
    assert [each.characterStyle is None for each in listSpans(styled, "A1")] == [
        True, False, True
    ]


def testFormattingGivenNoNamedStyleIsAVariationOfNone() -> None:
    assert listSpans(styled, "A1")[1].characterStyle == pybers.CharacterStyleApplied(
        "None", pybers.CharacterStyle(fontWeight=pybers.TypefaceWeight.BOLD)
    )


def testANamedCharacterStyleIsReadByName() -> None:
    assert listSpans(chosen, "G1")[1].characterStyle == pybers.CharacterStyleApplied(
        "Emphasis"
    )


def testASpanOverridingItsNamedCharacterStyleHoldsAVariationOfIt() -> None:
    assert listSpans(chosen, "I1")[1].characterStyle == pybers.CharacterStyleApplied(
        "Emphasis", pybers.CharacterStyle(fontWeight=pybers.TypefaceWeight.NORMAL)
    )


def testEachParagraphCarriesItsOwnParagraphStyle() -> None:
    _, richText = readRichCell(chosen, "J1")
    assert [
        (place.start, place.stop, each.paragraphStyle.name)
        for each, place in pybers.findParagraphSlices(richText)
    ] == [(0, 14, "Table Style 2"), (14, 31, "Heading"), (31, 46, "Table Style 2")]


def testAParagraphStoredWithNoStyleContinuesItsPredecessor() -> None:
    _, richText = readRichCell(styled, "K1")
    first, *rest = richText.paragraphs
    assert all(each.paragraphStyle is first.paragraphStyle for each in rest)


def testALineBreakStartsNoParagraph() -> None:
    text, richText = readRichCell(styled, "L1")
    assert " " in text and len(richText.paragraphs) == 2


def testARichCellHoldsItsParagraphStylesInItsRichTextAlone() -> None:
    table = pybers.open(findDocumentPath(chosen)).table("Table 1")
    assert table.cell("H1").paragraphStyle is None


def testOneSpanOverTheWholeTextKeepsACellRich() -> None:
    assert [each.text for each in listSpans(collapsed, "C1")] == [
        "Lorem \U0001F600 ipsum dolor"
    ]


def testARunCrossingAParagraphBreakIsReadAsASpanInEachParagraph() -> None:
    _, richText = readRichCell(styled, "K1")
    assert [len(each.spans) for each in richText.paragraphs] == [3, 1, 1]


@pytest.mark.parametrize("address", ["B1", "D1", "E1", "F1", "G1"])
def testUniformTextReadsAsPlain(address: str) -> None:
    cell = pybers.open(findDocumentPath(collapsed)).table("Table 1").cell(address)
    assert (cell.kind, cell.richText) == (pybers.CellKind.TEXT, None)


def testRichTextReadsBackEqualFromTheJsonForm() -> None:
    cell = pybers.open(findDocumentPath(chosen)).table("Table 1").cell("J1")
    read = pybers.parseJsonForm(pybers.formatJsonForm(cell))
    assert isinstance(read, pybers.Cell) and read.richText == cell.richText


@pytest.mark.parametrize(("change", "fault"), [
    (lambda form: form | {"richText": None}, "holds no richText"),
    (lambda form: form | {"kind": "text"}, "holds richText"),
    (lambda form: form | {"value": form["value"] + "!"}, "not hold the text its value"),
])
def testRichTextNotMatchingItsCellIsRejected(change: object, fault: str) -> None:
    cell = pybers.open(findDocumentPath(chosen)).table("Table 1").cell("J1")
    tree = json.loads(pybers.formatJsonForm(cell))
    cells = tree["table"]["cells"]
    cells[0] = change(cells[0])  # type: ignore[operator]
    with pytest.raises(pybers.JsonFormError, match=fault):
        pybers.parseJsonForm(json.dumps(tree))


def testShowPrintsEachSpanAsASliceThatPastesBack() -> None:
    result = runShowCommand(findDocumentPath(chosen), "Sheet 1::Table 1::I1")
    assert [each for each in listRichTextLines(result) if each.startswith("Span:")] == [
        'Span: "Lorem "   Slice: Sheet 1::Table 1::I1:slice(0:6)   '
        "Character style: none",
        'Span: "\U0001F600 ipsum"   Slice: Sheet 1::Table 1::I1:slice(6:13)   '
        "Character style: Emphasis; font-weight: normal",
        'Span: " dolor"   Slice: Sheet 1::Table 1::I1:slice(13:19)   '
        "Character style: none",
    ]


def testShowPrintsAPlainCellAsHoldingNoRichText() -> None:
    result = runShowCommand(findDocumentPath(collapsed), "Sheet 1::Table 1::B1")
    assert findLines(result, "Rich text") == ["Rich text: none"]


@pytest.mark.parametrize(("text", "shown"), [
    ("Lorem ", '"Lorem "'), ("a\nb", '"a\\A b"'), ("a\ns", '"a\\As"'),
    ('say "hi"\\', '"say \\"hi\\"\\\\"'), ("p q", '"p\\2028q"'),
])
def testSliceTextIsQuotedAsCssQuotesAString(text: str, shown: str) -> None:
    assert pybers.formatSliceText(text) == shown


@pytest.mark.parametrize(("stem", "address", "weight"), [
    (styled, "E1", pybers.TypefaceWeight.NORMAL),
    (styled, "F1", pybers.TypefaceWeight.NORMAL),
    (chosen, "G1", pybers.TypefaceWeight.BOLD),
    (chosen, "H1", pybers.TypefaceWeight.BOLD),
    (chosen, "I1", pybers.TypefaceWeight.NORMAL),
])
def testARunResolvesEachPropertyAsNumbersDrawsIt(
    stem: str, address: str, weight: pybers.TypefaceWeight
) -> None:
    table = pybers.open(findDocumentPath(stem)).table("Table 1")
    ipsum = pybers.TextSliceReference(table.cell(address).reference, 8, 13)
    assert table.cellCharacterStyleComputed(ipsum).fontWeight is weight


def testASliceReachingRunsThatShowDifferentStylesIsRejected() -> None:
    table = pybers.open(findDocumentPath(styled)).table("Table 1")
    across = pybers.TextSliceReference(table.cell("A1").reference, 0, 13)
    with pytest.raises(pybers.TextStyleError, match="more than one character style"):
        table.cellCharacterStyleComputed(across)


def testAParagraphOfRichTextReportsItsOwnComputedStyle() -> None:
    document = pybers.open(findDocumentPath(chosen))
    table = document.table("Table 1")
    second = pybers.TextSliceReference(table.cell("J1").reference, 14, 31)
    heading = document.styles.paragraphStyles
    assert table.cellParagraphStyleComputed(second).fontSize == next(
        each.properties.fontSize for each in heading if each.name == "Heading"
    )


def testOnlyAPlainCellReportsAComputedParagraphStyle() -> None:
    table = pybers.open(findDocumentPath(chosen)).table("Table 1")
    rich, plain = table.cell("J1"), table.cell("M1")
    assert rich.paragraphStyleComputed() is None
    assert json.loads(pybers.formatJsonForm(rich))["table"]["cells"][0][
        "paragraphStyleComputed"
    ] is None
    assert plain.paragraphStyleComputed() == table.cellParagraphStyleComputed("M1")


@pytest.mark.parametrize(
    "position", [3, 6, 19], ids=["inside", "at a boundary", "at the end"]
)
def testAnEmptySliceReachesNoCharacterWhereverItSits(position: int) -> None:
    table = pybers.open(findDocumentPath(styled)).table("Table 1")
    empty = pybers.TextSliceReference(table.cell("A1").reference, position, position)
    with pytest.raises(pybers.TextStyleError, match="reaches no character"):
        table.cellCharacterStyleComputed(empty)
