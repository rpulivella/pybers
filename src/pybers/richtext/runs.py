# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A cell's rich text: its paragraphs and its runs, each a partition of its text.

A cell is rich exactly while some run carries a character style or its paragraphs
follow different paragraph styles, which is when Numbers stores it so
(findings-04-text.md). Every offset counts Python characters.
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


__all__ = ["RichText", "RichTextParagraph", "RichTextRun"]
