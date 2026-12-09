# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Rich text: a cell's paragraphs and runs, and the slices of its text a caller styles.

A run table counts UTF-16 code units and a caller counts Python characters, and
`_units` is the one place either count becomes the other (findings-04-text.md).
"""

lazy from pybers.richtext.runs import RichText, RichTextParagraph, RichTextRun
lazy from pybers.richtext.slices import (
    RichTextError,
    formatSliceText,
    formatTextSlice,
    parseTextSlice,
    resolveTextSlice,
)

__all__ = [
    "RichText", "RichTextError", "RichTextParagraph", "RichTextRun", "formatSliceText",
    "formatTextSlice",
    "parseTextSlice", "resolveTextSlice",
]
