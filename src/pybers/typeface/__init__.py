# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The font feature: the fonts pybers knows, where it found each, and reading font files.
"""

from pybers.typeface._files import TypefaceError
from pybers.typeface.fonts import (
    TypefaceFont,
    TypefaceSlant,
    TypefaceSource,
    fontSuffixes,
)

# Lazy, so a style importing `TypefaceSlant` does not import the selection engine.
lazy from pybers.typeface.typefaces import Typefaces, openTypefaces

__all__ = [
    "TypefaceError", "TypefaceFont", "TypefaceSlant", "TypefaceSource", "Typefaces",
    "fontSuffixes",
    "openTypefaces",
]
