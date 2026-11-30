#!/usr/bin/env python3
"""\
A text style's text form: each property it states as a CSS declaration.

`font-family: Fira Sans; font-weight: 600; font-slant: normal; font-size: 18pt` is what
`pybers show` prints. A font prints as the fewest declarations that choose it: its
typeface, weight and slant where those choose it alone among the typefaces given, and
otherwise `font` and its PostScript name, which every machine reads alike. With no font,
`font-weight` and `font-slant` are the flags that ask for the typeface's own Bold or
italic. Properties pybers does not yet name stay out of the text form and in the JSON.
Reading it back, a typeface must be among the typefaces given, so the font set is the
font asked for.

UPDATES
2026-11-30  `line-height`, as CSS writes one, for PYB-268.
2026-11-30  `parseParagraphStyle` and `parseCharacterStyle`, for PYB-268.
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

from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any

from pybers.color.colors import Color
from pybers.errors import PybersError, composeChoiceRefusal, composeRefusal
from pybers.format.text import splitDeclarations
from pybers.style.text import parseLength
from pybers.style.typography import (
    CharacterStyle,
    ParagraphStyle,
    TextAlign,
    TextLineHeight,
    TextLineHeightMode,
    TextStyleBase,
    TypefaceWeight,
    boldWeight,
)
from pybers.typeface._files import TypefaceError
from pybers.typeface.fonts import TypefaceFont, TypefaceSlant

if TYPE_CHECKING:
    from pybers.typeface.typefaces import Typefaces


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


def formatLineHeight(lineHeight: TextLineHeight) -> str:
    """Return a line height as CSS writes one, a keyword before Numbers' other two.

    Lines are CSS's unitless multiple and Exactly its length, and CSS has no At Least
    or Between, so those take the menu's word before the length.
    """
    amount = lineHeight.amount
    match lineHeight.mode:
        case TextLineHeightMode.LINES:
            return str(amount)
        case TextLineHeightMode.EXACTLY:
            return formatPoints(amount)
        case TextLineHeightMode.AT_LEAST | TextLineHeightMode.BETWEEN:
            return f"{lineHeight.mode} {formatPoints(amount)}"


def parseLineHeight(text: str) -> TextLineHeight:
    """Return the line height `1.2`, `15.5pt`, `at-least 15.5pt` or `between 4pt` is."""
    words = text.split()
    if len(words) == 2 and words[0] in (TextLineHeightMode.AT_LEAST,
                                        TextLineHeightMode.BETWEEN):
        mode = TextLineHeightMode(words[0])
        return TextLineHeight(mode, parseLength(words[1], "line-height"))
    if len(words) == 1 and words[0].endswith("pt"):
        return TextLineHeight(
            TextLineHeightMode.EXACTLY, parseLength(words[0], "line-height")
        )
    try:
        lines = Decimal(text.strip())
    except InvalidOperation:
        lines = Decimal(0)
    if len(words) != 1 or not lines.is_finite() or lines <= 0:
        raise TextStyleError(composeRefusal(
            f"The line-height {text!r}", "is not a line height",
            "Give a multiple of lines such as 1.2, or points such as 15.5pt, "
            "at-least 15.5pt or between 4pt",
        ))
    return TextLineHeight(TextLineHeightMode.LINES, lines)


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
        if style.lineHeight is not None:
            declarations.append(f"line-height: {formatLineHeight(style.lineHeight)}")
        for name, length in (
            ("indent-first-line", style.indentFirstLine),
            ("indent-left", style.indentLeft),
            ("indent-right", style.indentRight),
        ):
            if length is not None:
                declarations.append(f"{name}: {formatPoints(length)}")
    return declarations


characterProperties: tuple[str, ...] = (
    "font", "font-family", "font-weight", "font-slant", "font-size", "text-color",
)
paragraphProperties: tuple[str, ...] = (
    "text-align", "line-height", "indent-first-line", "indent-left", "indent-right",
)
# CSS's keyword weights, which choose a font once a typeface is given.
keywordWeights: frozendict[str, int] = frozendict({"normal": 400, "bold": 700})


class TextStyleError(PybersError, ValueError):
    """A text style's text form states a property or a value its kind of style lacks."""


def readDeclarations(text: str, allowed: Sequence[str], kind: str) -> dict[str, str]:
    """Return each declaration by name, refusing a repeat and a property it lacks."""
    head, declarations = splitDeclarations(text)
    firstName, _, firstValue = head.partition(":")
    stated: dict[str, str] = {}
    for name, value in [(firstName.strip(), firstValue.strip()), *declarations]:
        if not name:
            continue
        if name in paragraphProperties and name not in allowed:
            raise TextStyleError(composeRefusal(
                f"The property {name}", f"is a paragraph's, and a {kind} takes "
                "character properties alone",
            ))
        if name not in allowed:
            raise composeChoiceRefusal(
                TextStyleError, name, f"a {kind} property", list(allowed)
            )
        if name in stated:
            raise TextStyleError(composeRefusal(
                f"The property {name}", "is stated twice", "State it once"
            ))
        stated[name] = value
    return stated


def parseKeyword[Keyword: (TypefaceWeight, TypefaceSlant, TextAlign)](
    name: str, text: str, keywords: type[Keyword]
) -> Keyword:
    """Return the keyword a property's value specifies, refusing one it lacks."""
    try:
        return keywords(text)
    except ValueError as exc:
        raise composeChoiceRefusal(
            TextStyleError, text, f"a {name} value", [each.value for each in keywords]
        ) from exc


def parseWeight(text: str) -> int:
    """Return a weight from 1 to 1000, or the one a CSS keyword stands for."""
    if text in keywordWeights:
        return keywordWeights[text]
    if not text.isdigit() or not 1 <= int(text) <= 1000:
        raise TextStyleError(composeRefusal(
            f"The font-weight {text!r}", "is not a weight",
            "Give a whole number from 1 to 1000, normal or bold",
        ))
    return int(text)


def findChoosingTypefaces(name: str, typefaces: Typefaces | None) -> Typefaces:
    """Return the typefaces a font is chosen among, refusing to choose without them."""
    if typefaces is None:
        raise TextStyleError(composeRefusal(
            f"The property {name}", "chooses a font, and no typefaces were given to "
            "choose it among", "Give the typefaces, such as pybers.openTypefaces()",
        ))
    return typefaces


def parseFont(stated: dict[str, str], typefaces: Typefaces | None) -> dict[str, Any]:
    """Return the font and flags the font declarations choose, as keyword arguments.

    With no font named, a weight or slant is the flag asking for the typeface's own
    Bold or italic, the only weights a flag reaches.
    """
    family, font = stated.get("font-family"), stated.get("font")
    weight, slant = stated.get("font-weight"), stated.get("font-slant")
    if family is not None and font is not None:
        raise TextStyleError(composeRefusal(
            "The properties font-family and font", "both choose a font",
            "Give one of them",
        ))
    if font is not None:
        found = findChoosingTypefaces("font", typefaces).font(postScriptName=font)
        if found is None:
            raise TextStyleError(composeRefusal(
                f"The font {font!r}", "is a PostScript name no typeface here has",
                "Give the PostScript name of a font pybers knows",
            ))
        return {
            "font": found,
            "fontWeight": None if weight is None
            else parseKeyword("font-weight", weight, TypefaceWeight),
            "fontSlant": None if slant is None
            else parseKeyword("font-slant", slant, TypefaceSlant),
        }
    if family is not None:
        chosen = findChoosingTypefaces("font-family", typefaces).font(
            family, parseWeight(weight or "normal"),
            TypefaceSlant.NORMAL if slant is None
            else parseKeyword("font-slant", slant, TypefaceSlant),
        )
        return {"font": chosen}
    if weight is not None and weight not in TypefaceWeight:
        raise TextStyleError(composeRefusal(
            f"The font-weight {weight!r}", "chooses a font, and no font-family "
            "says whose", "Give a font-family, or bold or normal alone",
        ))
    if slant == TypefaceSlant.OBLIQUE:
        raise TextStyleError(composeRefusal(
            "The font-slant oblique", "chooses a font, and no font-family says whose",
            "Give a font-family, or italic or normal alone",
        ))
    return {
        "fontWeight": None if weight is None else TypefaceWeight(weight),
        "fontSlant": None if slant is None
        else parseKeyword("font-slant", slant, TypefaceSlant),
    }


def parseCharacterFields(
    stated: dict[str, str], typefaces: Typefaces | None
) -> dict[str, Any]:
    """Return the character properties declarations state, as keyword arguments."""
    size, color = stated.get("font-size"), stated.get("text-color")
    return {
        **parseFont(stated, typefaces),
        "fontSize": None if size is None else parseLength(size, "font-size"),
        "textColor": None if color is None else Color.parse(color),
    }


def parseCharacterStyle(
    text: str, typefaces: Typefaces | None = None
) -> CharacterStyle:
    """Return the character style CSS declarations state, its font among `typefaces`."""
    stated = readDeclarations(text, characterProperties, "character style")
    return CharacterStyle(**parseCharacterFields(stated, typefaces))


def parseParagraphStyle(
    text: str, typefaces: Typefaces | None = None
) -> ParagraphStyle:
    """Return the paragraph style CSS declarations state, its font among `typefaces`."""
    stated = readDeclarations(
        text, (*characterProperties, *paragraphProperties), "paragraph style"
    )
    align, lineHeight = stated.get("text-align"), stated.get("line-height")

    def parseIndent(name: str) -> Decimal | None:
        return None if stated.get(name) is None else parseLength(stated[name], name)

    return ParagraphStyle(
        **parseCharacterFields(stated, typefaces),
        textAlign=None if align is None
        else parseKeyword("text-align", align, TextAlign),
        lineHeight=None if lineHeight is None else parseLineHeight(lineHeight),
        indentFirstLine=parseIndent("indent-first-line"),
        indentLeft=parseIndent("indent-left"), indentRight=parseIndent("indent-right"),
    )


__all__ = [
    "TextStyleError", "formatTextStyle", "parseCharacterStyle", "parseParagraphStyle",
]
