#!/usr/bin/env python3
"""\
A text style's text form: each property it states as a CSS declaration.

`font-family: Fira Sans; font-weight: 600; font-slant: normal; font-size: 18pt` is what
`pybers show` prints. A font prints as the fewest declarations that choose it: its
typeface, weight and slant where those choose it alone among the typefaces given, and
otherwise `font` and its PostScript name, which every machine reads alike. With no font,
`font-weight` and `font-slant` are the flags that ask for the typeface's own Bold or
italic. Properties pybers does not yet name stay out of the text form and in the JSON.

UPDATES
2026-11-26  Written for PYB-268.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/11/26"

from decimal import Decimal
from typing import TYPE_CHECKING

from pybers.style.typography import (
    ParagraphStyle,
    TextStyleBase,
    TypefaceWeight,
)
from pybers.typeface._files import TypefaceError
from pybers.typeface.fonts import TypefaceFont, TypefaceSlant

if TYPE_CHECKING:
    from pybers.typeface.typefaces import Typefaces

# CSS treats a weight of 600 or more as bold, which is where the bold flag agrees.
boldWeight: int = 600


def formatPoints(length: Decimal) -> str:
    """Return a length in points, `11pt`."""
    return f"{length}pt"


def checkFlagsAgree(style: TextStyleBase, font: TypefaceFont) -> bool:
    """Return whether a style's flags state only what its font already is."""
    weightAgrees = style.fontWeight is None or (
        (style.fontWeight is TypefaceWeight.BOLD) == (font.weight >= boldWeight)
    )
    slantAgrees = style.fontSlant is None or (
        (style.fontSlant is TypefaceSlant.ITALIC)
        == (font.slant is TypefaceSlant.ITALIC)
    )
    return weightAgrees and slantAgrees


def findChosenFont(font: str, typefaces: Typefaces | None) -> TypefaceFont | None:
    """Return the font a PostScript name specifies, if its weight and slant choose it.

    None where nobody here knows the name, or its typeface has another font alike.
    """
    found = None if typefaces is None else typefaces.font(postScriptName=font)
    if found is None or typefaces is None:
        return None
    try:
        typefaces.font(found.typeface, found.weight, found.slant)
    except TypefaceError:
        return None
    return found


def formatFontDeclarations(
    style: TextStyleBase, typefaces: Typefaces | None
) -> list[str]:
    """Return the declarations that choose a style's font, fewest first."""
    flags = [
        f"{name}: {value}"
        for name, value in (("font-weight", style.fontWeight),
                            ("font-slant", style.fontSlant))
        if value is not None
    ]
    if style.font is None:
        return flags
    chosen = findChosenFont(style.font, typefaces)
    if chosen is None or not checkFlagsAgree(style, chosen):
        return [f"font: {style.font}", *flags]
    return [
        f"font-family: {chosen.typeface}", f"font-weight: {chosen.weight}",
        f"font-slant: {chosen.slant}",
    ]


def formatTextStyle(
    style: TextStyleBase, typefaces: Typefaces | None = None
) -> list[str]:
    """Return the declarations a paragraph or character style states, one each.

    Without `typefaces` a font prints by its PostScript name, which needs no lookup.
    """
    declarations = formatFontDeclarations(style, typefaces)
    if style.fontSize is not None:
        declarations.append(f"font-size: {formatPoints(style.fontSize)}")
    if style.textColor is not None:
        declarations.append(f"text-color: {style.textColor}")
    if isinstance(style, ParagraphStyle):
        if style.textAlign is not None:
            declarations.append(f"text-align: {style.textAlign}")
        for name, length in (
            ("indent-first-line", style.indentFirstLine),
            ("indent-left", style.indentLeft),
            ("indent-right", style.indentRight),
        ):
            if length is not None:
                declarations.append(f"{name}: {formatPoints(length)}")
    return declarations


__all__ = ["formatTextStyle"]
