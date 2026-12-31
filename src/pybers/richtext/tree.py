# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A cell's rich text: a tree of paragraphs, each holding spans of its text.

The nodes own the text, and every position is computed by walking them rather than
stored, so no position can disagree with the text (docs/decisions.md). Numbers stores
a cell as rich text only while some span has a character style or its paragraphs have
different paragraph styles (findings-04-text.md). Every position counts Python
characters.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from itertools import pairwise

from pybers.dimensions import Dimensions, DimensionsContext
from pybers.errors import composeRejection
from pybers.richtext.slices import RichTextError
from pybers.style.typography import CharacterStyleApplied, ParagraphStyleApplied

# Ends every paragraph but the last, as Option-Return types it (findings-04-text.md).
paragraphBreak: str = "\n"


@dataclass(frozen=True, slots=True)
class RichTextSpan:
    """Part of one paragraph's text in one character style.

    A span with no character style shows its paragraph's.
    """

    text: str
    characterStyle: CharacterStyleApplied | None = None

    def __post_init__(self) -> None:
        if not self.text:
            raise RichTextError(composeRejection(
                "A span", "holds no text", "Give each span at least one character"
            ))


@dataclass(frozen=True, slots=True)
class RichTextParagraph:
    """One paragraph: its style, then its spans, then finally ending in the break."""

    paragraphStyle: ParagraphStyleApplied
    spans: tuple[RichTextSpan, ...] = ()

    def __post_init__(self) -> None:
        if paragraphBreak in self.text[:-1]:
            raise RichTextError(composeRejection(
                "A paragraph", "holds a paragraph break before its end",
                "Split it into a paragraph for each break",
            ))
        for first, second in pairwise(self.spans):
            if first.characterStyle == second.characterStyle:
                raise RichTextError(composeRejection(
                    "A paragraph", "holds two neighboring spans in one character "
                    "style", "Join them into one span",
                ))

    @property
    def text(self) -> str:
        """Return the concatenated text of the paragraph's spans."""
        return "".join(each.text for each in self.spans)


@dataclass(frozen=True, slots=True)
class RichText:
    """A cell's paragraphs in order, which compose its whole text."""

    paragraphs: tuple[RichTextParagraph, ...]

    def __post_init__(self) -> None:
        if not self.paragraphs:
            raise RichTextError(composeRejection(
                "A cell's rich text", "holds no paragraph", "Give it one at least"
            ))
        for each in self.paragraphs[:-1]:
            if not each.text.endswith(paragraphBreak):
                raise RichTextError(composeRejection(
                    "A paragraph before the last", "does not end in a paragraph "
                    "break", "Join it to the paragraph after it",
                ))
        if self.paragraphs[-1].text.endswith(paragraphBreak):
            raise RichTextError(composeRejection(
                "The last paragraph", "ends in a paragraph break, which begins "
                "another paragraph", "Give an empty paragraph after it",
            ))

    @property
    def text(self) -> str:
        """Return the concatenated text of the cell's paragraphs."""
        return "".join(each.text for each in self.paragraphs)

    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return the size this text takes, wrapped at its context's width if any."""
        # Imported here, as reading a font loads fontTools.
        from pybers.richtext.dimensions import measureRichText

        return measureRichText(self, context.styles, context.width)


def buildParagraph(
    paragraphStyle: ParagraphStyleApplied, spans: Iterable[RichTextSpan]
) -> RichTextParagraph:
    """Return a paragraph of spans, joining neighbors in one character style.

    The one place spans merge, as Numbers merges runs (`118b` A).
    """
    merged: list[RichTextSpan] = []
    for span in spans:
        if merged and merged[-1].characterStyle == span.characterStyle:
            merged[-1] = replace(merged[-1], text=merged[-1].text + span.text)
        else:
            merged.append(span)
    return RichTextParagraph(paragraphStyle, tuple(merged))


def findParagraphSlices(richText: RichText) -> list[tuple[RichTextParagraph, slice]]:
    """Return each paragraph with its position in the cell's text, in order.

    The one place a paragraph's position is computed.
    """
    found: list[tuple[RichTextParagraph, slice]] = []
    start = 0
    for paragraph in richText.paragraphs:
        end = start + len(paragraph.text)
        found.append((paragraph, slice(start, end)))
        start = end
    return found


def findSpanSlices(
    paragraph: RichTextParagraph, start: int
) -> list[tuple[RichTextSpan, slice]]:
    """Return each span with its position, for a paragraph beginning at `start`.

    The one place a span's position is computed.
    """
    found: list[tuple[RichTextSpan, slice]] = []
    for span in paragraph.spans:
        found.append((span, slice(start, start + len(span.text))))
        start += len(span.text)
    return found


def isPartReached(part: slice, within: slice) -> bool:
    """Return whether a slice holds any character of a paragraph or a span.

    An empty slice holds no character, so it reaches nothing, wherever it sits.
    """
    return bool(
        within.start < within.stop
        and part.start < within.stop and within.start < part.stop
    )


__all__ = [
    "RichText", "RichTextParagraph", "RichTextSpan", "buildParagraph", "isPartReached",
    "findParagraphSlices", "findSpanSlices", "paragraphBreak",
]
