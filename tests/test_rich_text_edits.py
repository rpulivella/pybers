# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Changing rich text in the model: splitting, styling and merging runs."""

from decimal import Decimal

import pybers
from pybers.richtext.edits import (
    applyRunStyles,
    buildPlainRichText,
    isTextPlain,
    mergeRuns,
    splitRuns,
)
from pybers.style.typography import resolveRunStyle

body: pybers.ParagraphStyleApplied = pybers.ParagraphStyleApplied("Body")
bold: pybers.CharacterStyleApplied = pybers.CharacterStyleApplied(
    "None", pybers.CharacterStyle(fontWeight=pybers.TypefaceWeight.BOLD)
)
text: str = "Lorem \U0001F600 ipsum\nsecond paragraph"


def listRunSpans(richText: pybers.RichText) -> list[tuple[int, int, bool]]:
    """Return each run's start, end and whether it carries a style."""
    return [
        (run.start, run.end, run.characterStyle is not None) for run in richText.runs
    ]


def testPlainTextTakesAParagraphPerBreakAndOneRun() -> None:
    plain = buildPlainRichText(text, body)
    assert [(each.start, each.end) for each in plain.paragraphs] == [(0, 14), (14, 30)]
    assert listRunSpans(plain) == [(0, 30, False)]


def testATrailingBreakStartsNoEmptyParagraph() -> None:
    assert len(buildPlainRichText("a\n", body).paragraphs) == 1


def testASplitCutsOnlyTheRunsASliceCrosses() -> None:
    runs = splitRuns((pybers.RichTextRun(0, 10), pybers.RichTextRun(10, 20)), 4, 10)
    assert [(run.start, run.end) for run in runs] == [(0, 4), (4, 10), (10, 20)]


def testNeighboringRunsOfOneStyleMerge() -> None:
    runs = (
        pybers.RichTextRun(0, 6, bold), pybers.RichTextRun(6, 13, bold),
        pybers.RichTextRun(13, 19),
    )
    assert [(run.start, run.end) for run in mergeRuns(runs)] == [(0, 13), (13, 19)]


def testStylingASliceStylesItsRunsAlone() -> None:
    styled = applyRunStyles(
        buildPlainRichText(text, body), 6, 13, lambda run, style: bold
    )
    assert listRunSpans(styled) == [(0, 6, False), (6, 13, True), (13, 30, False)]


def testStylingTheRestOfTheTextMergesIntoOneRun() -> None:
    styled = buildPlainRichText(text, body)
    for start, end in ((0, 6), (6, 13), (13, 30)):
        styled = applyRunStyles(styled, start, end, lambda run, style: bold)
    assert listRunSpans(styled) == [(0, 30, True)]


def testTextIsPlainOnlyWithNoRunStyleAndOneParagraphStyle() -> None:
    plain = buildPlainRichText(text, body)
    heading = pybers.RichTextParagraph(14, 30, pybers.ParagraphStyleApplied("Heading"))
    assert isTextPlain(plain)
    assert not isTextPlain(applyRunStyles(plain, 0, 3, lambda run, style: bold))
    assert not isTextPlain(pybers.RichText(
        (plain.paragraphs[0], heading), plain.runs
    ))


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
