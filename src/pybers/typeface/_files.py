# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The fonts a font file holds, read from its own tables by fontTools on any system.

A collection holds several fonts, and a variable font offers each named instance as a
font of its own, which is how a font menu lists it. A font whose PostScript name
starts with `.` is hidden by macOS and never offered, so it is omitted.

Private. The font feature's read half, reached by the catalog's extraction and by
reading a machine's fonts or a font file.
"""

import logging
import re
import struct
from collections.abc import Iterator
from pathlib import Path

from fontTools.ttLib import TTCollection, TTFont, TTLibError

from pybers.errors import PybersError, composeRejection, nothingRead
from pybers.typeface.fonts import (
    TypefaceFont,
    TypefaceSlant,
    TypefaceSource,
    fontSuffixes,
)

# The tag a collection opens with, rather than its suffix, which is not always kept.
collectionTag: bytes = b"ttcf"
# An instance with no PostScript name of its own records this name identifier.
noNameId: int = 0xFFFF
hiddenMarker: str = "."
# Words a font's name slants with, New Peninim's fonts being Inclined.
slantWords: tuple[str, ...] = ("italic", "oblique", "inclined")
nonAlphanumeric: re.Pattern[str] = re.compile(r"[^A-Za-z0-9]")
# `OS/2.fsSelection` and `head.macStyle` bits.
italicBit: int = 1 << 0
obliqueBit: int = 1 << 9
macBoldBit: int = 1 << 0
macItalicBit: int = 1 << 1
regularWeight: int = 400
boldWeight: int = 700
# A stored weight below Thin is a legacy scale's, Skia's 5 for Regular.
weightFloor: int = 100
weightCeiling: int = 1000
# The common weight names CSS Fonts 4 maps, longest first so `semibold` beats `bold`.
weightKeywords: tuple[tuple[str, int], ...] = (
    ("extralight", 200), ("ultralight", 200), ("extrabold", 800), ("ultrabold", 800),
    ("semibold", 600), ("demibold", 600), ("hairline", 100), ("thin", 100),
    ("light", 300), ("medium", 500), ("bold", 700), ("heavy", 900), ("black", 900),
)
# The name identifier of a font's PostScript name.
postScriptNameId: int = 6
# What a font file that fontTools cannot parse raises, and nothing broader.
unreadable: tuple[type[Exception], ...] = (
    TTLibError, OSError, struct.error, KeyError, AssertionError, ValueError,
)


# Why a file read as a font failed, in a rejection and in a skipped part alike.
unreadableCause: str = "is not a font file pybers can read"

# A library prints nothing, so fontTools' warnings reach only a caller's own handlers.
logging.getLogger("fontTools").addHandler(logging.NullHandler())


class TypefaceError(PybersError, ValueError):
    """A font file pybers cannot read, or a font it cannot find."""


def readFontSlant(ttFont: TTFont, styleName: str) -> TypefaceSlant:
    """Return a font's slant from its italic bit or its name, oblique where it says so.

    Apple's fonts set their italic bits unevenly, and this rule agrees with CoreText
    on 674 of the 676 fonts macOS offered on 24 November 2026, Zapfino and Brush
    Script setting a bit CoreText ignores. `post.italicAngle` was rejected, since
    a script font slopes without being italic.
    """
    words = styleName.lower()
    if "OS/2" in ttFont:
        selection = ttFont["OS/2"].fsSelection
        if selection & obliqueBit or "oblique" in words:
            return TypefaceSlant.OBLIQUE
        italic = bool(selection & italicBit)
    else:
        italic = bool(ttFont["head"].macStyle & macItalicBit)
    if italic or any(each in words for each in slantWords):
        return TypefaceSlant.OBLIQUE if "oblique" in words else TypefaceSlant.ITALIC
    return TypefaceSlant.NORMAL


def readNameWeight(styleName: str) -> int:
    """Return the weight a font's name states by a CSS keyword, regular where none."""
    words = nonAlphanumeric.sub("", styleName).lower()
    return next(
        (weight for keyword, weight in weightKeywords if keyword in words),
        regularWeight,
    )


def readFontWeight(ttFont: TTFont, styleName: str) -> int:
    """Return a font's weight, from its name where the font states none on the scale.

    A legacy font with no `OS/2` states bold in `head.macStyle`, Apple Chancery states
    a weight of 0, and Skia weighs its fonts from 0 to 5.
    """
    if "OS/2" not in ttFont:
        return boldWeight if ttFont["head"].macStyle & macBoldBit else regularWeight
    weight = int(ttFont["OS/2"].usWeightClass)
    return weight if weightFloor <= weight <= weightCeiling else readNameWeight(
        styleName
    )


def buildInstanceName(base: TypefaceFont, styleName: str) -> str:
    """Return the PostScript name CoreText gives an instance that states none.

    The default font's name, `_`, then the instance's with spaces as hyphens, as
    CoreText named all 78 such instances on the Mac measured on 24 November 2026,
    `CommitMonoV143-ExtraLight_200-Italic` among them. Adobe Technical Note 5902
    names them otherwise, and CoreText is what Numbers draws through.
    """
    return f"{base.postScriptName}_{styleName.replace(' ', '-')}"


def iterateInstances(
    ttFont: TTFont, base: TypefaceFont
) -> Iterator[tuple[str, str, dict[str, float]]]:
    """Yield each named instance's PostScript name, style name and coordinates.

    One at the default is omitted when it states no name, since CoreText offers it as
    the default font itself.
    """
    names = ttFont["name"]
    defaults = {axis.axisTag: axis.defaultValue for axis in ttFont["fvar"].axes}
    for instance in ttFont["fvar"].instances:
        styleName = names.getDebugName(instance.subfamilyNameID) or base.name
        stated = None if instance.postscriptNameID == noNameId else (
            names.getDebugName(instance.postscriptNameID) or base.postScriptName
        )
        if stated is not None or instance.coordinates != defaults:
            yield (
                stated or buildInstanceName(base, styleName), styleName,
                instance.coordinates,
            )


def readInstanceFonts(
    ttFont: TTFont, base: TypefaceFont, source: TypefaceSource, path: Path
) -> list[TypefaceFont]:
    """Return each named instance of a variable font as a font of its own."""
    axes = {axis.axisTag: axis for axis in ttFont["fvar"].axes}
    # Skia's axis runs from 0.48 to 3.2, a scale older than OpenType's.
    onScale = "wght" in axes and axes["wght"].maxValue >= weightFloor
    fonts: list[TypefaceFont] = []
    for postScriptName, styleName, coordinates in iterateInstances(ttFont, base):
        weight = coordinates.get("wght")
        if weight is None:
            weight = base.weight
        elif not onScale:
            weight = readNameWeight(styleName)
        slant = base.slant
        if coordinates.get("ital", 0) >= 1:
            slant = TypefaceSlant.ITALIC
        elif coordinates.get("slnt", 0) != 0:
            slant = TypefaceSlant.OBLIQUE
        fonts.append(TypefaceFont(
            typeface=base.typeface, name=styleName,
            postScriptName=postScriptName,
            weight=round(weight), slant=slant,
            source=source, file=path,
        ))
    return fonts


def readFonts(
    ttFont: TTFont, source: TypefaceSource, path: Path
) -> list[TypefaceFont]:
    """Return one font's font, and each named instance when it is variable."""
    names = ttFont["name"]
    postScriptName = names.getDebugName(postScriptNameId)
    typeface = names.getBestFamilyName()
    styleName = names.getBestSubFamilyName() or ""
    if postScriptName is None or typeface is None:
        return []
    base = TypefaceFont(
        typeface=typeface, name=styleName, postScriptName=postScriptName,
        weight=readFontWeight(ttFont, styleName),
        slant=readFontSlant(ttFont, styleName),
        source=source, file=path,
    )
    if "fvar" not in ttFont:
        return [base]
    return [base, *readInstanceFonts(ttFont, base, source, path)]


def openFontFile(path: Path) -> TTFont | TTCollection:
    """Return a font file opened lazily, as a collection when its first tag says so."""
    with path.open("rb") as stream:
        isCollection = stream.read(len(collectionTag)) == collectionTag
    return TTCollection(path, lazy=True) if isCollection else TTFont(path, lazy=True)


def readFileFonts(path: Path, source: TypefaceSource) -> tuple[TypefaceFont, ...]:
    """Return every font a font file offers, each PostScript name once, in file order.

    A file that is not a font, or one fontTools cannot parse, is rejected naming it.
    """
    try:
        opened = openFontFile(path)
        found: dict[str, TypefaceFont] = {}
        with opened:
            ttFonts = opened.fonts if isinstance(opened, TTCollection) else [opened]
            for ttFont in ttFonts:
                for font in readFonts(ttFont, source, path):
                    if not any(
                        each.startswith(hiddenMarker)
                        for each in (font.postScriptName, font.typeface)
                    ):
                        found.setdefault(font.postScriptName, font)
    except unreadable as exc:
        # The reader's own reason is chained, for `--debug` to show.
        raise TypefaceError(composeRejection(
            str(path), unreadableCause,
            None if path.suffix.lower() in fontSuffixes
            else "Give an .otf, .ttf or .ttc file", nothingRead,
        )) from exc
    return tuple(found.values())


__all__ = ["TypefaceError", "openFontFile", "readFileFonts", "unreadableCause"]
