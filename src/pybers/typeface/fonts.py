# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A font, one weight and slant of a typeface's design, and where pybers found it.

A style names a font by its PostScript name, `AvenirNext-DemiBold`, which is the one
name every system agrees on, so a `TypefaceFont` carries it beside the names a person
reads.
"""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePath

from pybers.absence import UNDETERMINED, WITHHELD

# Lazy, since the features name a style's values and a style imports this module.
lazy from pybers.typeface.features import TypefaceFeatures

# The suffixes a font file carries, each a font or a collection of them.
fontSuffixes: frozenset[str] = frozenset({".otf", ".ttf", ".ttc", ".otc"})


class TypefaceSlant(StrEnum):
    """Whether a font is upright, italic or oblique, as CSS `font-style` names them."""

    NORMAL = "normal"
    ITALIC = "italic"
    OBLIQUE = "oblique"


class TypefaceSource(StrEnum):
    """Where pybers found a font: its catalog, this machine or a font file."""

    CATALOG = "catalog"
    MACHINE = "machine"
    FILE = "file"


@dataclass(frozen=True, slots=True)
class TypefaceFont:
    """One font: its typeface, its name in it, its PostScript name and its design.

    `weight` is 1 to 1000, as CSS `font-weight`. `bold` is whether macOS calls it
    bold, which Numbers stores beside its name and draws by, recorded for the catalog's
    fonts and None for a font file's, since no data in a file gives macOS's verdict
    (findings-04-text.md). `features` is `WITHHELD` until `Typefaces.featuresFind`
    reads it, and `UNDETERMINED` where the font's file cannot be read.
    """

    typeface: str
    name: str
    postScriptName: str
    weight: int
    slant: TypefaceSlant
    source: TypefaceSource
    file: PurePath
    bold: bool | None = None
    features: TypefaceFeatures | UNDETERMINED | WITHHELD = WITHHELD


# Each font a caller gave as a `TypefaceFont`, by PostScript name, since a style keeps
# only that name and a font read from a file is not among the typefaces pybers knows.
fontsGiven: dict[str, TypefaceFont] = {}


def holdFontGiven(font: TypefaceFont) -> None:
    """Keep a font a caller gave, so a style naming it finds its file later."""
    fontsGiven[font.postScriptName] = font


__all__ = [
    "TypefaceFont", "TypefaceSlant", "TypefaceSource", "fontSuffixes", "fontsGiven",
    "holdFontGiven",
]
