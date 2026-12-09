# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Rich text: a cell's paragraphs and runs, and the slices of its text a caller styles.

Numbers counts positions in UTF-16 code units and a caller counts Python characters,
and `_units` is the one place that converts between them (findings-04-text.md).
"""

lazy from pybers.richtext.runs import (
    RichText,
    RichTextParagraph,
    RichTextRun,
    isPartReached,
)
lazy from pybers.richtext.slices import (
    RichTextError,
    formatSliceText,
    formatTextField,
    formatTextSlice,
    parseTextSlice,
    resolveTextSlice,
)

__all__ = [
    "RichText", "RichTextError", "RichTextParagraph", "RichTextRun", "formatSliceText",
    "formatTextField",
    "formatTextSlice",
    "isPartReached", "parseTextSlice", "resolveTextSlice",
]
