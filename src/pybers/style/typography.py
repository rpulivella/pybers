#!/usr/bin/env python3
"""\
A text style's properties, and the named paragraph and character styles of a document.

`ParagraphStyle` and `CharacterStyle` hold what a style states, as `CellStyle` does for
a box, so a property is None while the style leaves it to the text beneath. A paragraph
style carries every character property beside its own, since Numbers stores both on
one archive, and both share one base so the two never drift. Every property Numbers
stores that pybers does not yet name is carried by its archive field name, as protobuf
text, so it survives and shows rather than being dropped (findings-04-text.md).

UPDATES
2026-12-01  A font of weight 590 or more implies the bold flag, as Numbers sets it,
            for PYB-268.
2026-11-30  `ParagraphStyleChange` and `CharacterStyleChange`, for PYB-268.
2026-11-30  `lineHeight`, a paragraph's line spacing, for PYB-268.
2026-11-30  `font` takes a `TypefaceFont`, a named style carries its archive and its
            override count, for PYB-268.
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

from dataclasses import dataclass, field, fields, replace
from decimal import Decimal
from enum import StrEnum

from pybers.color.colors import Color
from pybers.typeface.fonts import TypefaceFont, TypefaceSlant


class TypefaceWeight(StrEnum):
    """The weight a style asks of its font's typeface, as CSS's two keywords name it.

    `bold` draws the typeface's own Bold, whatever weight the font is, as Numbers
    measured in 107-font-bold-italic.
    """

    NORMAL = "normal"
    BOLD = "bold"


class TextAlign(StrEnum):
    """Where a paragraph's lines sit across its width; `auto` follows its content."""

    AUTO = "auto"
    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"
    JUSTIFY = "justify"


class TextLineHeightMode(StrEnum):
    """How a paragraph's lines are spaced, as Numbers' Spacing menu names each way."""

    LINES = "lines"
    EXACTLY = "exactly"
    AT_LEAST = "at-least"
    BETWEEN = "between"


@dataclass(frozen=True, slots=True)
class TextLineHeight:
    """A paragraph's line spacing: a multiple of the font's lines, or points."""

    mode: TextLineHeightMode
    amount: Decimal


# Numbers flags SF Pro Semibold, 590, bold and Medium, 510, not (findings-04-text.md).
boldWeight: int = 590

type TextStyleFont = str | TypefaceFont


def findFontFlags(
    font: TextStyleFont | None, fontWeight: TypefaceWeight | None,
    fontSlant: TypefaceSlant | None,
) -> tuple[str | None, TypefaceWeight | None, TypefaceSlant | None]:
    """Return a font's PostScript name and the flags its traits give, as Numbers does.

    A flag the caller gave is kept, measured in 107-font-bold-italic.
    """
    if not isinstance(font, TypefaceFont):
        return font, fontWeight, fontSlant
    if fontWeight is None and font.weight >= boldWeight:
        fontWeight = TypefaceWeight.BOLD
    if fontSlant is None and font.slant is not TypefaceSlant.NORMAL:
        fontSlant = TypefaceSlant.ITALIC
    return font.postScriptName, fontWeight, fontSlant


@dataclass(frozen=True, slots=True, init=False)
class TextStyleBase:
    """The character properties both kinds of text style state.

    `font` holds a PostScript name, given as one or as a `TypefaceFont`, and
    `archiveFields` every other stored field by name.
    """

    font: str | None = None
    fontWeight: TypefaceWeight | None = None
    fontSlant: TypefaceSlant | None = None
    fontSize: Decimal | None = None
    textColor: Color | None = None
    archiveFields: frozendict[str, str] = field(default_factory=frozendict)

    def _characterAssign(
        self, font: TextStyleFont | None, fontWeight: TypefaceWeight | None,
        fontSlant: TypefaceSlant | None, fontSize: Decimal | int | None,
        textColor: Color | None, archiveFields: frozendict[str, str],
    ) -> None:
        """Hold the character properties, a font as its name, an int as its Decimal."""
        name, weight, slant = findFontFlags(font, fontWeight, fontSlant)
        if isinstance(fontSize, int) and not isinstance(fontSize, bool):
            fontSize = Decimal(fontSize)
        for each, value in (
            ("font", name), ("fontWeight", weight), ("fontSlant", slant),
            ("fontSize", fontSize), ("textColor", textColor),
            ("archiveFields", archiveFields),
        ):
            object.__setattr__(self, each, value)


@dataclass(frozen=True, slots=True, init=False)
class CharacterStyle(TextStyleBase):
    """What a character style states about a run of text, nothing it inherits."""

    def __init__(
        self, *, font: TextStyleFont | None = None,
        fontWeight: TypefaceWeight | None = None,
        fontSlant: TypefaceSlant | None = None,
        fontSize: Decimal | int | None = None, textColor: Color | None = None,
        archiveFields: frozendict[str, str] = frozendict(),
    ) -> None:
        """State a run's character properties, each None where the text decides."""
        self._characterAssign(
            font, fontWeight, fontSlant, fontSize, textColor, archiveFields
        )


@dataclass(frozen=True, slots=True, init=False)
class ParagraphStyle(TextStyleBase):
    """What a paragraph style states, its character properties and its paragraph's.

    `archiveParagraphFields` carries the paragraph fields pybers does not yet name.
    """

    textAlign: TextAlign | None = None
    lineHeight: TextLineHeight | None = None
    indentFirstLine: Decimal | None = None
    indentLeft: Decimal | None = None
    indentRight: Decimal | None = None
    archiveParagraphFields: frozendict[str, str] = field(default_factory=frozendict)

    def __init__(
        self, *, font: TextStyleFont | None = None,
        fontWeight: TypefaceWeight | None = None,
        fontSlant: TypefaceSlant | None = None,
        fontSize: Decimal | int | None = None, textColor: Color | None = None,
        archiveFields: frozendict[str, str] = frozendict(),
        textAlign: TextAlign | None = None,
        lineHeight: TextLineHeight | None = None,
        indentFirstLine: Decimal | int | None = None,
        indentLeft: Decimal | int | None = None,
        indentRight: Decimal | int | None = None,
        archiveParagraphFields: frozendict[str, str] = frozendict(),
    ) -> None:
        """State a paragraph's properties, each None where the text decides."""
        self._characterAssign(
            font, fontWeight, fontSlant, fontSize, textColor, archiveFields
        )
        object.__setattr__(self, "textAlign", textAlign)
        object.__setattr__(self, "lineHeight", lineHeight)
        for each, length in (
            ("indentFirstLine", indentFirstLine), ("indentLeft", indentLeft),
            ("indentRight", indentRight),
        ):
            if isinstance(length, int) and not isinstance(length, bool):
                length = Decimal(length)
            object.__setattr__(self, each, length)
        object.__setattr__(self, "archiveParagraphFields", archiveParagraphFields)


@dataclass(frozen=True, slots=True)
class ParagraphStyleNamed:
    """A named paragraph style, and whether Numbers lists it in its style menu.

    `_identifier` is its archive, None until a save creates it, and `_overrideCount`
    the count its archive records, carried since it cannot be derived (findings-06).
    """

    name: str
    properties: ParagraphStyle
    listed: bool
    _identifier: int | None = field(default=None, repr=False, compare=False)
    _overrideCount: int = field(default=0, repr=False, compare=False)


@dataclass(frozen=True, slots=True)
class CharacterStyleNamed:
    """A named character style, and whether Numbers lists it in its style menu.

    `_identifier` and `_overrideCount` are a paragraph style's, as `ParagraphStyleNamed`
    holds them.
    """

    name: str
    properties: CharacterStyle
    listed: bool
    _identifier: int | None = field(default=None, repr=False, compare=False)
    _overrideCount: int = field(default=0, repr=False, compare=False)


def updateTextStyle[StyleT: (CharacterStyle, ParagraphStyle)](
    base: StyleT, stated: StyleT
) -> StyleT:
    """Return `base` with each property `stated` gives, every other kept.

    A field `stated` carries by archive name replaces the same field of `base`.
    """
    changes = {
        each.name: getattr(stated, each.name) for each in fields(stated)
        if getattr(stated, each.name) is not None
        and not each.name.startswith("archive")
    }
    changes["archiveFields"] = base.archiveFields | stated.archiveFields
    if isinstance(base, ParagraphStyle) and isinstance(stated, ParagraphStyle):
        changes["archiveParagraphFields"] = (
            base.archiveParagraphFields | stated.archiveParagraphFields
        )
    return replace(base, **changes)


def countStatedProperties(style: TextStyleBase) -> int:
    """Return how many properties a style states, as `override_count` counts them.

    A field and its `_null` partner are one property, and a color stored twice counts
    once (findings-06-styles.md).
    """
    named = sum(
        getattr(style, each.name) is not None for each in fields(style)
        if not each.name.startswith("archive")
    )
    archived = [*style.archiveFields, *getattr(style, "archiveParagraphFields", ())]
    return named + len({name.removesuffix("_null") for name in archived})


@dataclass(frozen=True, slots=True)
class ParagraphStyleChange:
    """What updating or renaming a named paragraph style did: it before and after."""

    before: ParagraphStyleNamed
    after: ParagraphStyleNamed

    @property
    def changed(self) -> bool:
        """Report whether its name or any property differs."""
        return self.before != self.after


@dataclass(frozen=True, slots=True)
class CharacterStyleChange:
    """What updating or renaming a named character style did: it before and after."""

    before: CharacterStyleNamed
    after: CharacterStyleNamed

    @property
    def changed(self) -> bool:
        """Report whether its name or any property differs."""
        return self.before != self.after


@dataclass(frozen=True, slots=True)
class DocumentStyles:
    """The named paragraph and character styles a document keeps, each in file order."""

    paragraphStyles: tuple[ParagraphStyleNamed, ...] = ()
    characterStyles: tuple[CharacterStyleNamed, ...] = ()


__all__ = [
    "CharacterStyle", "CharacterStyleChange", "CharacterStyleNamed", "DocumentStyles",
    "ParagraphStyle", "ParagraphStyleChange",
    "ParagraphStyleNamed", "TextAlign", "TextLineHeight", "TextLineHeightMode",
    "TextStyleBase", "TypefaceWeight", "boldWeight", "countStatedProperties",
    "updateTextStyle",
]
