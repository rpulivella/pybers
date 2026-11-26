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

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from pybers.color.colors import Color
from pybers.typeface.fonts import TypefaceSlant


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


@dataclass(frozen=True, slots=True, kw_only=True)
class TextStyleBase:
    """The character properties both kinds of text style state.

    `font` is a PostScript name, and `archiveFields` every other stored field by name.
    """

    font: str | None = None
    fontWeight: TypefaceWeight | None = None
    fontSlant: TypefaceSlant | None = None
    fontSize: Decimal | None = None
    textColor: Color | None = None
    archiveFields: frozendict[str, str] = field(default_factory=frozendict)


@dataclass(frozen=True, slots=True, kw_only=True)
class CharacterStyle(TextStyleBase):
    """What a character style states about a run of text, nothing it inherits."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ParagraphStyle(TextStyleBase):
    """What a paragraph style states, its character properties and its paragraph's.

    `archiveParagraphFields` carries the paragraph fields pybers does not yet name.
    """

    textAlign: TextAlign | None = None
    indentFirstLine: Decimal | None = None
    indentLeft: Decimal | None = None
    indentRight: Decimal | None = None
    archiveParagraphFields: frozendict[str, str] = field(default_factory=frozendict)


@dataclass(frozen=True, slots=True)
class ParagraphStyleNamed:
    """A named paragraph style, and whether Numbers lists it in its style menu."""

    name: str
    properties: ParagraphStyle
    listed: bool


@dataclass(frozen=True, slots=True)
class CharacterStyleNamed:
    """A named character style, and whether Numbers lists it in its style menu."""

    name: str
    properties: CharacterStyle
    listed: bool


@dataclass(frozen=True, slots=True)
class DocumentStyles:
    """The named paragraph and character styles a document keeps, each in file order."""

    paragraphStyles: tuple[ParagraphStyleNamed, ...] = ()
    characterStyles: tuple[CharacterStyleNamed, ...] = ()


__all__ = [
    "CharacterStyle", "CharacterStyleNamed", "DocumentStyles", "ParagraphStyle",
    "ParagraphStyleNamed", "TextAlign", "TextStyleBase", "TypefaceWeight",
]
