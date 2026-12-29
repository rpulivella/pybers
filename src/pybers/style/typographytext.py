# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The CSS text form of a text style, one declaration per property it states.

`pybers show` prints a style as, for example, `font-family: Fira Sans; font-weight: 600;
font-slant: normal; font-size: 18pt`. A font prints as the fewest declarations that
identify it. When its typeface, weight and slant identify exactly one font among the
typefaces given, those three print, and otherwise `font` prints its PostScript name,
which reads the same on every machine. A style with no font prints `font-weight` and
`font-slant` as the flags asking for the typeface's own Bold or italic. A property
pybers does not model appears only in the JSON form. Parsing requires the typeface to
be among the typefaces given, so the parsed font is exactly the one requested.

A paragraph style a cell follows prints as its named style's name, then the
declarations its variation states: `Heading; font-weight: bold`. A name holding `;`,
`:` or a quote is quoted as JSON quotes it, and `none` is no style of the cell's own.
"""

import re
from collections.abc import Callable, Sequence
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any

from pybers.color.colors import Color
from pybers.errors import composeChoiceRejection, composeRejection
from pybers.format.text import formatQuoted, parseQuoted, splitDeclarations
from pybers.style.text import parseLength
from pybers.style.typography import (
    INITIAL,
    CharacterStyle,
    CharacterStyleApplied,
    FontVariantAat,
    FontVariantEntry,
    FontVariantValue,
    ParagraphStyle,
    ParagraphStyleApplied,
    TextAlign,
    TextLineHeight,
    TextLineHeightMode,
    TextStyleBase,
    TextStyleError,
    TextTransform,
    TypefaceWeight,
    boldWeight,
    fontVariantLonghandNames,
)
from pybers.typeface._files import TypefaceError
from pybers.typeface.fonts import TypefaceFont, TypefaceSlant

if TYPE_CHECKING:
    from pybers.typeface.typefaces import Typefaces


# CSS's keyword for a property set explicitly to none, showing its own default.
initialKeyword: str = "initial"


def formatPoints(length: Decimal) -> str:
    """Return a length in points, `11pt`."""
    return f"{length}pt"


def isFontFlagsMatched(style: TextStyleBase, font: TypefaceFont) -> bool:
    """Return whether a style's bold and italic flags match its font's own traits."""
    weightAgrees = style.fontWeight is None or (
        (style.fontWeight is TypefaceWeight.BOLD) == (font.weight >= boldWeight)
    )
    slantAgrees = style.fontSlant is None or (
        (style.fontSlant is TypefaceSlant.ITALIC)
        == (font.slant is TypefaceSlant.ITALIC)
    )
    return weightAgrees and slantAgrees


def findChosenFont(font: str, typefaces: Typefaces | None) -> TypefaceFont | None:
    """Return the font a PostScript name specifies, when its traits identify it.

    Return None when no typeface given knows the name, or when its typeface has
    another font of the same weight and slant.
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
    """Return the fewest declarations that identify a style's font, and its flags."""
    flags = [
        f"{name}: {value}"
        for name, value in (("font-weight", style.fontWeight),
                            ("font-slant", style.fontSlant))
        if value is not None
    ]
    if style.font is None:
        return flags
    if style.font is INITIAL:
        return [f"font: {initialKeyword}", *flags]
    chosen = findChosenFont(style.font, typefaces)
    if chosen is None or not isFontFlagsMatched(style, chosen):
        return [f"font: {style.font}", *flags]
    return [
        f"font-family: {chosen.typeface}", f"font-weight: {chosen.weight}",
        f"font-slant: {chosen.slant}",
    ]


# A percentage of the font size, as `letter-spacing` takes one.
letterSpacingPattern: re.Pattern[str] = re.compile(r"(-?\d+(?:\.\d+)?)%")
# CSS's keyword for a property's ordinary state: no features, or no added spacing.
normalKeyword: str = "normal"


def parseLetterSpacing(text: str) -> Decimal:
    """Return the percentage of the font size a `letter-spacing` value states, `10%`.

    Numbers stores a fraction of the font size (120), as a CSS percentage is. An em
    inherits as a fixed length in CSS, so it is not one, and `normal` and `0` are zero.
    """
    stated = text.strip()
    if stated in (normalKeyword, "0"):
        return Decimal(0)
    found = letterSpacingPattern.fullmatch(stated)
    if found is None:
        raise TextStyleError(composeRejection(
            f"The letter-spacing {text!r}", "is not a percentage",
            "Write it as `10%`, a fraction of the font size",
        ))
    return Decimal(found[1])


def formatLineHeight(lineHeight: TextLineHeight) -> str:
    """Return a line height as CSS text, such as `1.2`, `15.5pt` or `at-least 15.5pt`.

    Lines map to CSS's unitless multiple and Exactly to a length. CSS has no At
    Least or Between, so those two print a keyword before the length.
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
    """Return the line height a `line-height` value states.

    It takes a multiple of lines, `1.2`, or points: `15.5pt`, `at-least 15.5pt` or
    `between 4pt`.
    """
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
        lines = Decimal("NaN")
    if len(words) != 1 or not lines.is_finite():
        raise TextStyleError(composeRejection(
            f"The line-height {text!r}", "is neither a multiple of lines nor "
            "a length in points",
            "Write it as 1.2, 15.5pt, at-least 15.5pt or between 4pt",
        ))
    return TextLineHeight(TextLineHeightMode.LINES, lines)


def formatFontVariant(fontVariant: tuple[FontVariantEntry, ...] | INITIAL) -> str:
    """Return features as the `font-variant` shorthand, `normal` for none stated."""
    if fontVariant is INITIAL:
        return normalKeyword
    return " ".join(str(each) for each in fontVariant)


# One `font-variant` word: a keyword, `styleset(4)`, or a pair such as `aat(99 0)`.
fontVariantWord: re.Pattern[str] = re.compile(r"aat\([^)]*\)|styleset\([^)]*\)|\S+")


def parseFontVariantWords(
    name: str, text: str
) -> tuple[FontVariantEntry, ...] | INITIAL:
    """Return the values one `font-variant` declaration states, `normal` as none."""
    words = fontVariantWord.findall(text)
    if words == [normalKeyword] and name != "font-variant":
        raise TextStyleError(composeRejection(
            f"The {name} normal", "clears a longhand, which is a removal rather "
            "than a value", f"Remove the property {name} instead, or state "
            "font-variant: normal for no features at all",
        ))
    if words == [normalKeyword]:
        return INITIAL
    entries: list[FontVariantEntry] = []
    for word in words:
        if word.startswith("aat(") and name == "font-variant":
            entries.append(FontVariantAat.parse(word))
            continue
        value = parseKeyword(name, word, FontVariantValue)
        if name != "font-variant" and value.longhand != name:
            raise TextStyleError(composeRejection(
                f"The value {value}", f"belongs to {value.longhand}, not {name}",
                f"State it in {value.longhand} or font-variant",
            ))
        entries.append(value)
    if not entries:
        raise TextStyleError(composeRejection(
            f"The property {name}", "states no value", "Give a value, or normal",
        ))
    return tuple(entries)


def parseFontVariant(
    stated: dict[str, str],
) -> tuple[FontVariantEntry, ...] | INITIAL | None:
    """Return the features the shorthand and its longhands state, in their order.

    A longhand replaces what the shorthand states for it, as in CSS. `normal`, the
    font's own default, is `INITIAL`, which only the shorthand states.
    """
    named = [name for name in stated if name.startswith("font-variant")]
    if not named:
        return None
    entries: list[FontVariantEntry] = []
    for name in named:
        parsed = parseFontVariantWords(name, stated[name])
        if parsed is INITIAL:
            entries = []
            continue
        if name != "font-variant":
            entries = [
                each for each in entries
                if not isinstance(each, FontVariantValue) or each.longhand != name
            ]
        entries.extend(parsed)
    return tuple(entries) if entries else INITIAL


def formatTextStyle(
    style: TextStyleBase, typefaces: Typefaces | None = None
) -> list[str]:
    """Return one CSS declaration for each property a text style states.

    Without `typefaces`, a font prints as its PostScript name, which needs no
    lookup.
    """
    declarations = formatFontDeclarations(style, typefaces)
    if style.fontSize is not None:
        declarations.append(f"font-size: {formatPoints(style.fontSize)}")
    if style.textColor is not None:
        color = initialKeyword if style.textColor is INITIAL else style.textColor
        declarations.append(f"text-color: {color}")
    if style.textTransform is not None:
        declarations.append(f"text-transform: {style.textTransform}")
    if style.fontVariant is not None:
        declarations.append(f"font-variant: {formatFontVariant(style.fontVariant)}")
    if style.letterSpacing is not None:
        spacing = style.letterSpacing
        # CSS reads a zero letter spacing back as `normal`.
        shown = normalKeyword if spacing.is_zero() else f"{spacing}%"
        declarations.append(f"letter-spacing: {shown}")
    if style.baselineShift is not None:
        declarations.append(f"baseline-shift: {formatPoints(style.baselineShift)}")
    if isinstance(style, ParagraphStyle):
        if style.textAlign is not None:
            declarations.append(f"text-align: {style.textAlign}")
        if style.lineHeight is INITIAL:
            declarations.append(f"line-height: {initialKeyword}")
        elif style.lineHeight is not None:
            declarations.append(f"line-height: {formatLineHeight(style.lineHeight)}")
        for name, length in (
            ("indent-first-line", style.indentFirstLine),
            ("indent-left", style.indentLeft),
            ("indent-right", style.indentRight),
            ("space-before", style.spaceBefore),
            ("space-after", style.spaceAfter),
        ):
            if length is not None:
                declarations.append(f"{name}: {formatPoints(length)}")
    return declarations


characterProperties: tuple[str, ...] = (
    "font", "font-family", "font-weight", "font-slant", "font-size", "text-color",
    "text-transform", "font-variant", *fontVariantLonghandNames, "letter-spacing",
    "baseline-shift",
)
paragraphProperties: tuple[str, ...] = (
    "text-align", "line-height", "indent-first-line", "indent-left", "indent-right",
    "space-before", "space-after",
)
# Every property a paragraph style's text states, as its declarations name them.
textProperties: tuple[str, ...] = (*characterProperties, *paragraphProperties)
# CSS's weight keywords, which identify a font only once a typeface is given.
keywordWeights: frozendict[str, int] = frozendict({"normal": 400, "bold": 700})


def readDeclarations(text: str, allowed: Sequence[str], kind: str) -> dict[str, str]:
    """Return each declaration's value by property, rejecting a repeat or unknown one.
    """
    head, declarations = splitDeclarations(text)
    firstName, _, firstValue = head.partition(":")
    stated: dict[str, str] = {}
    for name, value in [(firstName.strip(), firstValue.strip()), *declarations]:
        if not name:
            continue
        if name in paragraphProperties and name not in allowed:
            raise TextStyleError(composeRejection(
                f"The property {name}",
                f"applies only to a paragraph style, not to a {kind}",
            ))
        if name not in allowed:
            raise composeChoiceRejection(
                TextStyleError, name, f"a {kind} property", list(allowed)
            )
        if name in stated:
            raise TextStyleError(composeRejection(
                f"The property {name}", "is stated twice", "State it once"
            ))
        stated[name] = value
    return stated


def parseKeyword[Keyword: (
    TypefaceWeight, TypefaceSlant, TextAlign, TextTransform, FontVariantValue
)](
    name: str, text: str, keywords: type[Keyword]
) -> Keyword:
    """Return the keyword a property's value specifies, rejecting one it does not take.
    """
    try:
        return keywords(text)
    except ValueError as exc:
        raise composeChoiceRejection(
            TextStyleError, text, f"a {name} value", [each.value for each in keywords]
        ) from exc


def parseWeight(text: str) -> int:
    """Return a weight given as a number or as a CSS keyword."""
    if text in keywordWeights:
        return keywordWeights[text]
    try:
        return int(text)
    except ValueError as exc:
        raise TextStyleError(composeRejection(
            f"The font-weight {text!r}", "is neither a whole number nor a keyword",
            "Give a weight such as 400, 600, normal or bold",
        )) from exc


# The typefaces a parse chooses a font among, or what reads them when one is named.
type ParsingTypefaces = Typefaces | Callable[[], Typefaces] | None


def findChoosingTypefaces(name: str, typefaces: ParsingTypefaces) -> Typefaces:
    """Return the typefaces to choose a font from, raising when none were given.

    The one place a parse needs typefaces, so text naming no font never reads them.
    """
    if typefaces is None:
        raise TextStyleError(composeRejection(
            f"The property {name}", "needs typefaces to choose a font from, and "
            "none were given", "Pass the typefaces, such as pybers.openTypefaces()",
        ))
    return typefaces() if callable(typefaces) else typefaces


def parseFont(stated: dict[str, str], typefaces: ParsingTypefaces) -> dict[str, Any]:
    """Return the font and flags the font declarations state, as keyword arguments.

    Without `font-family` or `font`, `font-weight` and `font-slant` set the bold and
    italic flags, so they take only bold, italic and normal.
    """
    family, font = stated.get("font-family"), stated.get("font")
    weight, slant = stated.get("font-weight"), stated.get("font-slant")
    if family is not None and font is not None:
        raise TextStyleError(composeRejection(
            "The properties font-family and font", "both specify a font",
            "Give only one of them",
        ))
    if font is not None:
        found: TypefaceFont | INITIAL | None = (
            INITIAL if font == initialKeyword
            else findChoosingTypefaces("font", typefaces).font(postScriptName=font)
        )
        if found is None:
            raise TextStyleError(composeRejection(
                f"The font {font!r}", "is not the PostScript name of any font "
                "among the typefaces given", "Give the PostScript name of one of them",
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
        raise TextStyleError(composeRejection(
            f"The font-weight {weight!r}", "needs a font-family, since a weight "
            "alone can only be bold or normal", "Add a font-family, or use bold or "
            "normal",
        ))
    if slant == TypefaceSlant.OBLIQUE:
        raise TextStyleError(composeRejection(
            "The font-slant oblique", "needs a font-family, since a slant alone "
            "can only be italic or normal",
            "Add a font-family, or use italic or normal",
        ))
    return {
        "fontWeight": None if weight is None else TypefaceWeight(weight),
        "fontSlant": None if slant is None
        else parseKeyword("font-slant", slant, TypefaceSlant),
    }


def parseCharacterFields(
    stated: dict[str, str], typefaces: ParsingTypefaces
) -> dict[str, Any]:
    """Return the character properties the declarations state, as keyword arguments."""
    size, color = stated.get("font-size"), stated.get("text-color")
    transform = stated.get("text-transform")
    spacing, shift = stated.get("letter-spacing"), stated.get("baseline-shift")
    return {
        **parseFont(stated, typefaces),
        "fontSize": None if size is None else parseLength(size, "font-size"),
        "textColor": (
            None if color is None else INITIAL if color == initialKeyword
            else Color.parse(color)
        ),
        "textTransform": None if transform is None
        else parseKeyword("text-transform", transform, TextTransform),
        "fontVariant": parseFontVariant(stated),
        "letterSpacing": None if spacing is None else parseLetterSpacing(spacing),
        "baselineShift": None if shift is None else parseLength(
            shift, "baseline-shift",
            fix="Specify a baseline shift as `3pt`, positive to raise the text or "
            "negative to lower it",
        ),
    }


def parseCharacterStyle(
    text: str, typefaces: ParsingTypefaces = None
) -> CharacterStyle:
    """Return the character style CSS text states, its font chosen from `typefaces`."""
    stated = readDeclarations(text, characterProperties, "character style")
    return CharacterStyle(**parseCharacterFields(stated, typefaces))


def parseParagraphStyle(
    text: str, typefaces: ParsingTypefaces = None
) -> ParagraphStyle:
    """Return the paragraph style CSS text states, its font chosen from `typefaces`."""
    stated = readDeclarations(text, textProperties, "paragraph style")
    align, lineHeight = stated.get("text-align"), stated.get("line-height")

    def parseSpacing(name: str) -> Decimal | None:
        return None if stated.get(name) is None else parseLength(stated[name], name)

    return ParagraphStyle(
        **parseCharacterFields(stated, typefaces),
        textAlign=None if align is None
        else parseKeyword("text-align", align, TextAlign),
        lineHeight=(
            None if lineHeight is None else INITIAL if lineHeight == initialKeyword
            else parseLineHeight(lineHeight)
        ),
        indentFirstLine=parseSpacing("indent-first-line"),
        indentLeft=parseSpacing("indent-left"),
        indentRight=parseSpacing("indent-right"),
        spaceBefore=parseSpacing("space-before"),
        spaceAfter=parseSpacing("space-after"),
    )


# The characters that make a style's name ambiguous among declarations.
nameQuotedCharacters: frozenset[str] = frozenset(';:"\\')


def formatStyleApplied(
    name: str, variation: TextStyleBase | None, typefaces: Typefaces | None
) -> str:
    """Return a named style and its variation as text, `Heading; font-weight: bold`.

    Paragraph styles and character styles both print this way.
    """
    if not name or name == "none" or name != name.strip() or (
        nameQuotedCharacters & set(name)
    ):
        name = formatQuoted(name)
    stated = [] if variation is None else formatTextStyle(variation, typefaces)
    return "; ".join([name, *stated])


def formatParagraphStyleApplied(
    applied: ParagraphStyleApplied, typefaces: Typefaces | None = None
) -> str:
    """Return a cell's paragraph style as `Heading; font-weight: bold`."""
    return formatStyleApplied(applied.name, applied.variation, typefaces)


def formatCharacterStyleApplied(
    applied: CharacterStyleApplied, typefaces: Typefaces | None = None
) -> str:
    """Return a span's character style as `Emphasis; font-weight: normal`."""
    return formatStyleApplied(applied.name, applied.variation, typefaces)


def parseStyleApplied[StyleT: (CharacterStyle, ParagraphStyle)](
    text: str, parseStyle: Callable[[str, ParsingTypefaces], StyleT], kind: str,
    typefaces: ParsingTypefaces,
) -> tuple[str, StyleT | None] | StyleT | None:
    """Return the named style and variation text specifies, or a bare variation.

    This is the one reader of the style a paragraph or a span follows. `Heading`
    and `Heading; font-weight: bold` give a name, declarations alone give a
    variation, and `none` gives None.
    """
    head, declarations = splitDeclarations(text)
    if text.strip() == "none":
        return None
    if ":" in head and not head.startswith('"'):
        return parseStyle(text, typefaces)
    name: str | None = head
    if head.startswith('"'):
        name = parseQuoted(head)
        if name is None:
            raise TextStyleError(composeRejection(
                f"The style name {head}", "is not one quoted string",
                'Write it as "Name", a quote inside escaped as \\"',
            ))
    if not name:
        raise TextStyleError(composeRejection(
            f"The {kind} style", "gives no style's name", "Give the name first",
        ))
    stated = "; ".join(f"{key}: {value}" for key, value in declarations)
    return name, parseStyle(stated, typefaces) if stated else None


def parseParagraphStyleApplied(
    text: str, typefaces: ParsingTypefaces = None
) -> ParagraphStyleApplied | ParagraphStyle | None:
    """Return the paragraph style text specifies for a cell, None for `none`.

    `Heading` and `Heading; font-weight: bold` follow a named style, and declarations
    alone, `font-weight: bold`, are a variation over the cell's section's style.
    """
    parsed = parseStyleApplied(text, parseParagraphStyle, "paragraph", typefaces)
    return ParagraphStyleApplied(*parsed) if isinstance(parsed, tuple) else parsed


def parseCharacterStyleApplied(
    text: str, typefaces: ParsingTypefaces = None
) -> CharacterStyleApplied | CharacterStyle | None:
    """Return the character style text specifies for a slice, None for `none`.

    `Emphasis` and `Emphasis; font-weight: bold` follow a named style, and
    declarations alone, `font-weight: bold`, are a variation of the style `None`.
    """
    parsed = parseStyleApplied(text, parseCharacterStyle, "character", typefaces)
    return CharacterStyleApplied(*parsed) if isinstance(parsed, tuple) else parsed


__all__ = [
    "ParsingTypefaces", "TextStyleError", "formatCharacterStyleApplied",
    "formatParagraphStyleApplied", "formatStyleApplied",
    "formatTextStyle", "textProperties",
    "parseCharacterStyle", "parseCharacterStyleApplied", "parseParagraphStyle",
    "parseParagraphStyleApplied", "parseStyleApplied",
]
