# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Change a cell's rich text by slice, and find when it is plain.

Each function returns a new `RichText` and leaves the old one intact, so a change can
report the old one as its value before. Neighboring spans of one style merge, and text
with no styled span and a single paragraph style is plain text, as Numbers stores it
(findings-04-text.md).
"""

from collections.abc import Callable
from dataclasses import replace
from itertools import pairwise

from pybers.richtext.tree import (
    RichText,
    RichTextParagraph,
    RichTextSpan,
    buildParagraph,
    findParagraphSlices,
    findSpanSlices,
    isPartReached,
    paragraphBreak,
)
from pybers.style.typography import CharacterStyleApplied, ParagraphStyleApplied

# Takes a span's paragraph style and character style, and returns the style it takes.
type SpanStyleBuilder = Callable[
    [ParagraphStyleApplied, CharacterStyleApplied | None], CharacterStyleApplied | None
]


def buildPlainRichText(text: str, paragraphStyle: ParagraphStyleApplied) -> RichText:
    """Return plain text as rich text: one paragraph per break, each holding one span.

    This is what a plain cell becomes when part of it is first styled, each paragraph
    taking the style the cell had (findings-04-text.md, `117b` K). Text ending in a
    break ends in an empty paragraph, as `07` A1 does.
    """
    lines = text.split(paragraphBreak)
    return RichText(tuple(
        RichTextParagraph(paragraphStyle, (RichTextSpan(line),) if line else ())
        for line in [each + paragraphBreak for each in lines[:-1]] + lines[-1:]
    ))


def listStylesApplied(
    richText: RichText,
) -> list[ParagraphStyleApplied | CharacterStyleApplied]:
    """Return each paragraph's style and each span's, in the text's order."""
    found: list[ParagraphStyleApplied | CharacterStyleApplied] = []
    for paragraph in richText.paragraphs:
        found.append(paragraph.paragraphStyle)
        found += [
            each.characterStyle for each in paragraph.spans
            if each.characterStyle is not None
        ]
    return found


def applySpanStyles(
    richText: RichText, within: slice, build: SpanStyleBuilder
) -> RichText:
    """Return rich text in which the text inside a slice takes the style `build` gives.

    A span the slice cuts is split at its edges, and neighbors left in one style merge.
    """
    paragraphs = []
    for paragraph, place in findParagraphSlices(richText):
        if not isPartReached(place, within):
            paragraphs.append(paragraph)
            continue
        pieces = []
        for span, where in findSpanSlices(paragraph, place.start):
            cuts = sorted({where.start, where.stop, *(
                each for each in (within.start, within.stop)
                if where.start < each < where.stop
            )})
            for first, last in pairwise(cuts):
                style = span.characterStyle
                if isPartReached(slice(first, last), within):
                    style = build(paragraph.paragraphStyle, style)
                pieces.append(RichTextSpan(
                    span.text[first - where.start:last - where.start], style
                ))
        paragraphs.append(buildParagraph(paragraph.paragraphStyle, pieces))
    return RichText(tuple(paragraphs))


def applyParagraphStyles(
    richText: RichText, within: slice | None,
    build: Callable[[ParagraphStyleApplied], ParagraphStyleApplied],
) -> RichText:
    """Return rich text in which `build` styles each paragraph a slice reaches.

    With no slice, every paragraph is styled, even in empty text.
    """
    return RichText(tuple(
        replace(paragraph, paragraphStyle=build(paragraph.paragraphStyle))
        if within is None or isPartReached(place, within) else paragraph
        for paragraph, place in findParagraphSlices(richText)
    ))


def isTextPlain(richText: RichText) -> bool:
    """Report whether no span carries a style and one paragraph style covers the text.

    Numbers then stores a plain string, as `117b` B and `118b` D, E and F show.
    """
    return all(
        span.characterStyle is None
        for paragraph in richText.paragraphs for span in paragraph.spans
    ) and len({
        (each.paragraphStyle.name, each.paragraphStyle.variation)
        for each in richText.paragraphs
    }) == 1


__all__ = [
    "SpanStyleBuilder", "applyParagraphStyles", "applySpanStyles",
    "buildPlainRichText", "isTextPlain", "listStylesApplied",
]
