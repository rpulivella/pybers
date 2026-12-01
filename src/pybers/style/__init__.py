#!/usr/bin/env python3
"""\
The style feature: a cell's box, the fills that paint it, the text styles, and both
archive halves.

UPDATES
2026-11-26  The text styles and a document's named styles, for PYB-268.
2026-11-19  `CellStyleProperty` exported, for PYB-290.
2026-11-17  The stroke family, for PYB-266.
2026-11-12  Written for PYB-265.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/11/12"

from pybers.style.cells import (
    CellStyle,
    CellStylePaddingSides,
    CellStyleProperty,
    CellStyleTextWrap,
    CellStyleVerticalAlign,
)
from pybers.style.dependents import (
    FontDependents,
    PartDependent,
    PartDependentKind,
    formatPartDependents,
)
from pybers.style.fills import Fill, FillGradient, FillImage, FillNone, FillType
from pybers.style.strokes import (
    Stroke,
    StrokeBrush,
    StrokeCap,
    StrokeDash,
    StrokeEmpty,
    StrokeError,
    StrokeFrame,
    StrokeJoin,
    StrokePattern,
    StrokePatterned,
    StrokePatternType,
    StrokeSolid,
    formatStroke,
)
from pybers.style.text import (
    CellStyleError,
    formatCellStyle,
    parseCellStyle,
    parseLength,
)
from pybers.style.typography import (
    CharacterStyle,
    CharacterStyleChange,
    CharacterStyleNamed,
    DocumentStyles,
    ParagraphStyle,
    ParagraphStyleChange,
    ParagraphStyleNamed,
    TextAlign,
    TextLineHeight,
    TextLineHeightMode,
    TextStyleBase,
    TextStyleError,
    TypefaceWeight,
)
from pybers.style.typographytext import (
    formatTextStyle,
    parseCharacterStyle,
    parseParagraphStyle,
)

__all__ = [
    "CellStyle", "CellStylePaddingSides", "CellStyleProperty", "CellStyleTextWrap",
    "CellStyleVerticalAlign",
    "Fill", "FillGradient", "FillImage", "FillNone", "FillType", "CellStyleError",
    "formatCellStyle", "parseCellStyle", "parseLength", "formatStroke",
    "Stroke", "StrokeBrush", "StrokeCap", "StrokeDash", "StrokeEmpty", "StrokeError",
    "StrokeFrame", "StrokeJoin", "StrokePattern", "StrokePatternType",
    "StrokePatterned", "StrokeSolid",
    "CharacterStyle", "CharacterStyleChange", "CharacterStyleNamed", "DocumentStyles",
    "ParagraphStyle", "ParagraphStyleChange",
    "ParagraphStyleNamed", "TextAlign", "TextLineHeight", "TextLineHeightMode",
    "TextStyleBase", "TypefaceWeight",
    "TextStyleError", "formatTextStyle", "parseCharacterStyle", "parseParagraphStyle",
    "FontDependents", "PartDependent", "PartDependentKind", "formatPartDependents",
]
