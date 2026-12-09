# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Rich text: the slices of a cell's text a caller styles.

A run table counts UTF-16 code units and a caller counts Python characters, and
`_units` is the one place either count becomes the other (findings-04-text.md).
"""

from pybers.richtext.slices import (
    RichTextError,
    formatTextSlice,
    parseTextSlice,
    resolveTextSlice,
)

__all__ = ["RichTextError", "formatTextSlice", "parseTextSlice", "resolveTextSlice"]
