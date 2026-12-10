# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A cell's rich text: its paragraphs and its runs, each list covering the whole text.

A cell is rich only while some run has a character style or its paragraphs have
different paragraph styles, which is when Numbers stores it as rich text
(findings-04-text.md). Every position counts Python characters.
"""

from dataclasses import dataclass

from pybers.style.typography import CharacterStyleApplied, ParagraphStyleApplied


@dataclass(frozen=True, slots=True)
class RichTextParagraph:
    """One paragraph of a cell's text, its break included, and its paragraph style."""

    start: int
    end: int
    paragraphStyle: ParagraphStyleApplied


@dataclass(frozen=True, slots=True)
class RichTextRun:
    """Characters carrying one character style, or None where they follow the paragraph.
    """

    start: int
    end: int
    characterStyle: CharacterStyleApplied | None = None


@dataclass(frozen=True, slots=True)
class RichText:
    """A cell's paragraphs and runs, each list covering its whole text in order."""

    paragraphs: tuple[RichTextParagraph, ...]
    runs: tuple[RichTextRun, ...]


def findPartHolding[Part: (RichTextParagraph, RichTextRun)](
    parts: tuple[Part, ...], position: int
) -> Part:
    """Return the paragraph or run holding a character, the last one past the text."""
    return [each for each in parts if each.start <= position][-1]


def isPartReached(
    part: RichTextParagraph | RichTextRun, within: slice[int, int, None]
) -> bool:
    """Return whether a slice holds any character of a paragraph or a run."""
    return part.start < within.stop and within.start < part.end


__all__ = [
    "RichText", "RichTextParagraph", "RichTextRun", "findPartHolding", "isPartReached",
]
