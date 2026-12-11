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
lazy from pybers.typeface._features import findTypefaceFeatures
lazy from pybers.typeface.features import TypefaceFeatures, TypefaceStyleset

# Lazy, so a style importing `TypefaceSlant` does not import the selection engine.
lazy from pybers.typeface.typefaces import Typefaces, openTypefaces

__all__ = [
    "TypefaceError", "TypefaceFeatures", "TypefaceFont", "TypefaceSlant",
    "TypefaceSource", "TypefaceStyleset", "Typefaces", "fontSuffixes",
    "openTypefaces", "findTypefaceFeatures",
]
