# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The style feature: a cell's box, its fills, the text styles and both archive halves.
"""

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
    PartDependentShown,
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
    INITIAL,
    CharacterStyle,
    CharacterStyleApplied,
    CharacterStyleChange,
    CharacterStyleNamed,
    DocumentStyles,
    FontVariantAat,
    FontVariantValue,
    ParagraphStyle,
    ParagraphStyleApplied,
    ParagraphStyleChange,
    ParagraphStyleNamed,
    ParagraphStyleProperty,
    TextAlign,
    TextLineHeight,
    TextLineHeightMode,
    TextStyleBase,
    TextStyleError,
    TextTransform,
    TypefaceWeight,
    fontVariantOffValues,
)
from pybers.style.typographytext import (
    formatCharacterStyleApplied,
    formatParagraphStyleApplied,
    formatTextStyle,
    parseCharacterStyle,
    parseCharacterStyleApplied,
    parseParagraphStyle,
    parseParagraphStyleApplied,
)

__all__ = [
    "CellStyle", "CellStylePaddingSides", "CellStyleProperty", "CellStyleTextWrap",
    "CellStyleVerticalAlign",
    "Fill", "FillGradient", "FillImage", "FillNone", "FillType", "CellStyleError",
    "formatCellStyle", "parseCellStyle", "parseLength", "formatStroke",
    "Stroke", "StrokeBrush", "StrokeCap", "StrokeDash", "StrokeEmpty", "StrokeError",
    "StrokeFrame", "StrokeJoin", "StrokePattern", "StrokePatternType",
    "StrokePatterned", "StrokeSolid",
    "CharacterStyle", "CharacterStyleApplied", "CharacterStyleChange",
    "CharacterStyleNamed", "DocumentStyles",
    "ParagraphStyle", "ParagraphStyleApplied", "ParagraphStyleChange",
    "ParagraphStyleNamed", "ParagraphStyleProperty", "TextAlign", "TextLineHeight",
    "TextLineHeightMode",
    "TextTransform",
    "FontVariantAat",
    "fontVariantOffValues",
    "FontVariantValue",
    "INITIAL",
    "TextStyleBase", "TypefaceWeight",
    "TextStyleError", "formatCharacterStyleApplied", "formatParagraphStyleApplied",
    "formatTextStyle",
    "parseCharacterStyle", "parseCharacterStyleApplied", "parseParagraphStyle",
    "parseParagraphStyleApplied",
    "FontDependents", "PartDependent", "PartDependentKind", "PartDependentShown",
    "formatPartDependents",
]
