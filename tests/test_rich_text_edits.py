# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Changing rich text in the model: its tree of paragraphs and spans."""

from decimal import Decimal

import pytest

import pybers
from pybers.richtext.edits import (
    applyParagraphStyles,
    applySpanStyles,
    buildPlainRichText,
    isTextPlain,
)
from pybers.style.typography import resolveRunStyle

body: pybers.ParagraphStyleApplied = pybers.ParagraphStyleApplied("Body")
heading: pybers.ParagraphStyleApplied = pybers.ParagraphStyleApplied("Heading")
bold: pybers.CharacterStyleApplied = pybers.CharacterStyleApplied(
    "None", pybers.CharacterStyle(fontWeight=pybers.TypefaceWeight.BOLD)
)
text: str = "Lorem \U0001F600 ipsum\nsecond paragraph"


def listSpans(richText: pybers.RichText) -> list[list[tuple[str, bool]]]:
    """Return each paragraph's spans, each its text and whether it carries a style."""
    return [
        [(span.text, span.characterStyle is not None) for span in paragraph.spans]
        for paragraph in richText.paragraphs
    ]


def testPlainTextTakesAParagraphPerBreakEachOneSpan() -> None:
    plain = buildPlainRichText(text, body)
    assert [place for _, place in pybers.findParagraphSlices(plain)] == [
        slice(0, 14), slice(14, 30)
    ]
    assert listSpans(plain) == [
        [("Lorem \U0001F600 ipsum\n", False)], [("second paragraph", False)]
    ]


def testATrailingBreakEndsInAnEmptyParagraphAsNumbersStores() -> None:
    plain = buildPlainRichText("a\n", body)
    assert [each.text for each in plain.paragraphs] == ["a\n", ""]


def testStylingASliceCutsTheSpanItCrosses() -> None:
    styled = applySpanStyles(
        buildPlainRichText(text, body), slice(6, 13), lambda paragraph, style: bold
    )
    assert listSpans(styled) == [
        [("Lorem ", False), ("\U0001F600 ipsum", True), ("\n", False)],
        [("second paragraph", False)],
    ]


def testStylingASliceAcrossABreakStylesASpanInEachParagraph() -> None:
    styled = applySpanStyles(
        buildPlainRichText(text, body), slice(8, 20), lambda paragraph, style: bold
    )
    assert listSpans(styled) == [
        [("Lorem \U0001F600 ", False), ("ipsum\n", True)],
        [("second", True), (" paragraph", False)],
    ]


def testStylingTheRestOfTheTextMergesIntoOneSpanPerParagraph() -> None:
    styled = buildPlainRichText(text, body)
    for start, end in ((0, 6), (6, 13), (13, 30)):
        styled = applySpanStyles(
            styled, slice(start, end), lambda paragraph, style: bold
        )
    assert listSpans(styled) == [
        [("Lorem \U0001F600 ipsum\n", True)], [("second paragraph", True)]
    ]


def testStylingAParagraphLeavesTheOthers() -> None:
    styled = applyParagraphStyles(
        buildPlainRichText(text, body), slice(20, 21), lambda style: heading
    )
    assert [each.paragraphStyle for each in styled.paragraphs] == [body, heading]


def testTextIsPlainOnlyWithNoSpanStyleAndOneParagraphStyle() -> None:
    plain = buildPlainRichText(text, body)
    assert isTextPlain(plain)
    assert not isTextPlain(
        applySpanStyles(plain, slice(0, 3), lambda paragraph, style: bold)
    )
    assert not isTextPlain(
        applyParagraphStyles(plain, slice(20, 21), lambda style: heading)
    )


@pytest.mark.parametrize(("build", "fault"), [
    (lambda: pybers.RichTextSpan(""), "holds no text"),
    (lambda: pybers.RichTextParagraph(body, (pybers.RichTextSpan("a\nb"),)),
     "holds a paragraph break before its end"),
    (lambda: pybers.RichTextParagraph(
        body, (pybers.RichTextSpan("a"), pybers.RichTextSpan("b"))
    ), "two neighboring spans in one character style"),
    (lambda: pybers.RichText(()), "holds no paragraph"),
    (lambda: pybers.RichText((
        pybers.RichTextParagraph(body, (pybers.RichTextSpan("a"),)),
        pybers.RichTextParagraph(body, (pybers.RichTextSpan("b"),)),
    )), "does not end in a paragraph break"),
    (lambda: pybers.RichText((
        pybers.RichTextParagraph(body, (pybers.RichTextSpan("a\n"),)),
    )), "ends in a paragraph break"),
])
def testATreeThatDisagreesWithItsTextIsRejected(build: object, fault: str) -> None:
    with pytest.raises(pybers.RichTextError, match=fault):
        build()  # type: ignore[operator]


def testARunVariationOutranksItsNamedStyleAndItsParagraph() -> None:
    shown = resolveRunStyle(
        pybers.ParagraphStyle(fontWeight=pybers.TypefaceWeight.BOLD, fontSize=18),
        pybers.CharacterStyle(fontWeight=pybers.TypefaceWeight.BOLD),
        pybers.CharacterStyle(fontWeight=pybers.TypefaceWeight.NORMAL),
    )
    assert (shown.fontWeight, shown.fontSize) == (
        pybers.TypefaceWeight.NORMAL, Decimal(18)
    )


def testANamedCharacterStyleOutranksItsParagraph() -> None:
    shown = resolveRunStyle(
        pybers.ParagraphStyle(fontWeight=pybers.TypefaceWeight.NORMAL),
        pybers.CharacterStyle(fontWeight=pybers.TypefaceWeight.BOLD), None,
    )
    assert shown.fontWeight is pybers.TypefaceWeight.BOLD
