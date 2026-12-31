# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
How wide a font draws characters and how tall it sets a line, read on this machine.

Widths come from the font's own tables: its advances, its pair kerning, and the glyphs
its features substitute. pybers does not shape text, so whatever needs a shaper is
`UNDETERMINED`: a joining script, a combining mark, or a character the font lacks,
which macOS draws in another font.

Private. The font feature's read half for dimensions, reached by rich text alone.
"""

import functools
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont
from fontTools.varLib.varStore import VarStoreInstancer

from pybers.absence import UNDETERMINED
from pybers.style.typography import (
    FontVariantAat,
    FontVariantEntry,
    FontVariantPair,
    fontVariantPairs,
)
from pybers.typeface._features import tagPairs
from pybers.typeface._files import (
    iterateInstances,
    openFontFile,
    postScriptNameId,
    unreadable,
)
from pybers.typeface._numerals import findFeatureLookups, findFontInFile
from pybers.typeface._substitution import (
    GlyphTable,
    PlacedGlyph,
    applySubstitutions,
    iterateSubtables,
)
from pybers.typeface.fonts import TypefaceFont

# The features CoreText applies unasked, the ligatures only where no letter spacing is.
defaultTags: frozenset[str] = frozenset({"ccmp", "locl", "rlig", "calt"})
ligatureTags: frozenset[str] = frozenset({"liga", "clig"})
kerningTag: str = "kern"
# What macOS adds to a font whose accented capitals leave its line, of its reach.
addedLeadingShare: float = 0.2
# The capital whose height decides it, measured in 142 to 146.
accentedCapital: str = "\u00c9"
# How near two heights in font units are one height, a variable font's being computed.
unitTolerance: float = 0.5
pairAdjustment: int = 2
# How many runs of text one font's reader holds the widths of.
heldWidths: int = 20_000
# Marks a kerning value's device as an index into a variable font's own changes.
variationIndexFormat: int = 0x8000
# What a reader needs once its file is closed.
heldTables: tuple[str, ...] = (
    "GSUB", "GPOS", kerningTag, "hhea", "head", "hmtx", "OS/2", "HVAR", "gvar",
    "glyf",
)
# Blocks whose letters join, stack or reorder: Hebrew to Arabic, Indic, and Southeast
# Asian scripts, which also break lines by dictionary.
shapedRanges: tuple[tuple[int, int], ...] = (
    (0x0590, 0x08FF), (0x0900, 0x109F), (0x1780, 0x18AF), (0xFB1D, 0xFDFF),
    (0xFE70, 0xFEFF),
)


@dataclass(frozen=True, slots=True)
class FontLine:
    """A line of one font at one size: each part in points, unrounded.

    `leading` is what macOS adds where the gap rounds to nothing, `UNDETERMINED` where
    no rule for it is known.
    """

    ascent: float
    descent: float
    gap: float
    leading: float | UNDETERMINED = 0.0


@dataclass(slots=True, eq=False)
class FontReader:
    """One font's tables, held once its file is closed, and its widths by feature.

    `variation` is a variable font's design at one named instance, None for any other.
    """

    ttFont: TTFont
    unitsPerEm: int
    characters: dict[int, str]
    variation: FontVariation | None = None
    accentTop: float | None = None
    glyphTable: GlyphTable | None = None
    # What was already measured, since one row asks for its whole table's.
    widths: dict[
        tuple[str, frozenset[str], float], tuple[float, ...] | UNDETERMINED
    ] = field(default_factory=dict)
    pairs: dict[tuple[str, str], float] = field(default_factory=dict)

    def lineFind(self, size: float) -> FontLine:
        """Return the line this font sets at a size."""
        header, scale = self.ttFont["hhea"], size / self.unitsPerEm
        ascent, descent, gap = (
            stated + (0 if self.variation is None else self.variation.metricFind(tag))
            for tag, stated in (
                ("hasc", header.ascent), ("hdsc", header.descent),
                ("hlgp", header.lineGap),
            )
        )
        return FontLine(
            ascent * scale, -descent * scale, gap * scale,
            findAddedLeading(self.accentTop, ascent, -descent, gap, scale),
        )

    def advanceFind(self, glyph: str) -> float:
        """Return how far a glyph advances, in the font's own units."""
        if self.variation is not None:
            return self.variation.advanceFind(glyph)
        return float(self.ttFont["hmtx"].metrics[glyph][0])

    def isDrawable(self, text: str) -> bool:
        """Report whether this font holds every character, so none is substituted."""
        return all(ord(each) in self.characters for each in text)

    def widthsFind(
        self, text: str, tags: frozenset[str], size: float
    ) -> tuple[float, ...] | UNDETERMINED:
        """Return how far each character advances, its kerning with the next included.

        A ligature's width is its first character's, and the others advance nothing.
        """
        key = text, tags, size
        if key not in self.widths:
            if len(self.widths) >= heldWidths:
                self.widths.clear()
            self.widths[key] = self.widthsMeasure(*key)
        return self.widths[key]

    def widthsMeasure(
        self, text: str, tags: frozenset[str], size: float
    ) -> tuple[float, ...] | UNDETERMINED:
        """Measure what `widthsFind` returns, from the font's own tables."""
        # Apple's `trak` table is omitted, since Numbers ignores it (143).
        if any(isShaped(each) for each in text) or not self.isDrawable(text):
            return UNDETERMINED
        drawn = self.substitute([
            (position, self.characters[ord(each)]) for position, each in enumerate(text)
        ], tags)
        if drawn is UNDETERMINED:
            return UNDETERMINED
        widths = [0.0] * len(text)
        scale = size / self.unitsPerEm
        for index, (position, glyph) in enumerate(drawn):
            widths[position] += self.advanceFind(glyph) * scale
            if index + 1 < len(drawn):
                widths[position] += self.pairFind(glyph, drawn[index + 1][1]) * scale
        return tuple(widths)

    def substitute(
        self, glyphs: list[PlacedGlyph], tags: frozenset[str]
    ) -> list[PlacedGlyph] | UNDETERMINED:
        """Return the glyphs a run draws, each with the character it begins at."""
        if "morx" in self.ttFont:
            # Its defaults change no width measured in 138, and a feature asked for may.
            asked = tags - defaultTags - ligatureTags
            return UNDETERMINED if asked else glyphs
        if "GSUB" not in self.ttFont:
            return glyphs
        if self.glyphTable is None:
            self.glyphTable = GlyphTable(self.ttFont)
        return applySubstitutions(self.glyphTable, tags, glyphs)

    def pairFind(self, first: str, second: str) -> float:
        """Return the kerning between two glyphs, in the font's own units."""
        key = first, second
        if key not in self.pairs:
            self.pairs[key] = readPairKerning(
                self.ttFont, first, second, self.variation
            )
        return self.pairs[key]


class FontVariation:
    """A variable font's design at one named instance: its widths and its line."""

    def __init__(self, ttFont: TTFont, coordinates: dict[str, float]) -> None:
        """Hold the glyphs drawn at these coordinates, each table they need read."""
        self.glyphs = ttFont.getGlyphSet(location=coordinates)
        location, axes = self.glyphs.location, ttFont["fvar"].axes
        self.metrics: dict[str, float] = {}
        self.positioning: VarStoreInstancer | None = None
        if "MVAR" in ttFont:
            table = ttFont["MVAR"].table
            store = VarStoreInstancer(table.VarStore, axes, location)
            self.metrics = {
                each.ValueTag: store[each.VarIdx] for each in table.ValueRecord
            }
        held = getattr(ttFont["GDEF"].table, "VarStore", None) if (
            "GDEF" in ttFont
        ) else None
        if held is not None:
            self.positioning = VarStoreInstancer(held, axes, location)

    def advanceFind(self, glyph: str) -> float:
        """Return how far a glyph advances here."""
        return float(self.glyphs[glyph].width)

    def metricFind(self, tag: str) -> float:
        """Return how far a metric of the font moves here, 0 for one that does not."""
        return self.metrics.get(tag, 0.0)

    def deviceFind(self, device: Any) -> float:
        """Return how far a kerning value moves here."""
        if device is None or self.positioning is None or (
            device.DeltaFormat != variationIndexFormat
        ):
            return 0.0
        return float(self.positioning[(device.StartSize << 16) + device.EndSize])


def findAccentTop(ttFont: TTFont, coordinates: dict[str, float] | None) -> float | None:
    """Return how high a font's accented capital rises, None for a font with none."""
    glyph = (ttFont.getBestCmap() or {}).get(ord(accentedCapital))
    if glyph is None:
        return None
    glyphs = ttFont.getGlyphSet(location=coordinates)
    pen = BoundsPen(glyphs)
    glyphs[glyph].draw(pen)
    return None if pen.bounds is None else float(pen.bounds[3])


def findNearestWhole(number: float) -> int:
    """Return the nearest whole number, a half rounding up, as Numbers rounds."""
    return int(number + 0.5)


def findAddedLeading(
    accentTop: float | None, ascent: float, descent: float, gap: float, scale: float
) -> float | UNDETERMINED:
    """Return the leading macOS adds to a line, in points, given its font's own units.

    A font whose gap rounds to nothing and whose accented capital rises past its stated
    ascent gains a fifth of its rounded reach. Where the two meet exactly, one stating
    no gap gains nothing, and no rule is known for one that states a gap
    (findings-04-text.md).
    """
    if findNearestWhole(gap * scale) > 0:
        return 0.0
    if accentTop is None or accentTop < ascent - unitTolerance:
        return 0.0
    if accentTop > ascent + unitTolerance:
        reach = findNearestWhole(ascent * scale) + findNearestWhole(descent * scale)
        return reach * addedLeadingShare
    return UNDETERMINED if gap else 0.0


def isShaped(character: str) -> bool:
    """Report whether a character's width depends on a shaper, or on a tab stop."""
    point = ord(character)
    return any(start <= point <= end for start, end in shapedRanges) or (
        unicodedata.category(character) in ("Mn", "Mc", "Me", "Cf", "Cc")
    )


def readPairKerning(
    ttFont: TTFont, first: str, second: str, variation: FontVariation | None
) -> float:
    """Return two glyphs' kerning, from `GPOS` where a font has it, else `kern`."""
    if "GPOS" in ttFont:
        lookups = findFeatureLookups(ttFont, (kerningTag,), "GPOS")
        for index in sorted(lookups.get(kerningTag, ())):
            for kind, subtable in iterateSubtables(ttFont["GPOS"].table, index):
                if kind != pairAdjustment or first not in subtable.Coverage.glyphs:
                    continue
                value = findPairValue(subtable, first, second, variation)
                if value is not None:
                    return value
        if lookups:
            return 0
    if kerningTag not in ttFont:
        return 0
    return next((
        float(table.kernTable[first, second]) for table in ttFont[kerningTag].kernTables
        if (first, second) in getattr(table, "kernTable", {})
    ), 0)


def findPairValue(
    subtable: Any, first: str, second: str, variation: FontVariation | None
) -> float | None:
    """Return what one subtable moves a pair by, None where it omits the pair."""
    if subtable.Format == 1:
        pairSet = subtable.PairSet[subtable.Coverage.glyphs.index(first)]
        record = next((
            each for each in pairSet.PairValueRecord if each.SecondGlyph == second
        ), None)
        if record is None:
            return None
    else:
        record = subtable.Class1Record[
            subtable.ClassDef1.classDefs.get(first, 0)
        ].Class2Record[subtable.ClassDef2.classDefs.get(second, 0)]
    value = float(getattr(record.Value1, "XAdvance", 0) or 0)
    if variation is not None:
        value += variation.deviceFind(getattr(record.Value1, "XAdvDevice", None))
    return value


def findFeatureTags(
    fontVariant: Sequence[FontVariantEntry], spaced: bool
) -> frozenset[str] | UNDETERMINED:
    """Return the features a run draws with, `UNDETERMINED` for a pair no tag names.

    Each value's tag follows from the pairs it stores, so a value added to
    `FontVariantValue` needs nothing here. Letter spacing turns ligatures off.
    """
    on = {*defaultTags, *(() if spaced else ligatureTags)}
    off: set[str] = set()
    for entry in fontVariant:
        pairs: tuple[FontVariantPair, ...] = (
            ((entry.featureType, entry.featureSelector),)
            if isinstance(entry, FontVariantAat) else fontVariantPairs[entry]
        )
        for pair in pairs:
            tag = next((tag for tag, held in tagPairs.items() if pair in held), None)
            if tag is None:
                return UNDETERMINED
            # A tag's first pair turns it on, and any second turns it off.
            (on if tagPairs[tag][0] == pair else off).add(tag)
    return frozenset(on - off)


def findFontReader(font: TypefaceFont) -> FontReader | UNDETERMINED:
    """Return a font's reader, `UNDETERMINED` where its file is not on this machine."""
    file = Path(font.file)
    try:
        status = file.stat()
    except OSError:
        return UNDETERMINED
    return readFontReader(file, font, status.st_mtime_ns, status.st_size)


@functools.lru_cache(maxsize=64)
def readFontReader(
    file: Path, font: TypefaceFont, modified: int, size: int
) -> FontReader | UNDETERMINED:
    """Return one font's tables from its file, cached by its time and size.

    Every table is read before the file closes. A font macOS redraws by type size, one
    with an `opsz` axis, and one only Apple's `kerx` kerns are `UNDETERMINED`.
    """
    try:
        with openFontFile(file) as opened:
            ttFont = findFontInFile(opened, font.postScriptName)
            if ttFont is None or "hmtx" not in ttFont or (
                "kerx" in ttFont and kerningTag not in ttFont
            ):
                return UNDETERMINED
            variation = coordinates = None
            if "fvar" in ttFont:
                if any(each.axisTag == "opsz" for each in ttFont["fvar"].axes):
                    return UNDETERMINED
                default = ttFont["name"].getDebugName(postScriptNameId)
                if default != font.postScriptName:
                    base = replace(font, postScriptName=default or "")
                    coordinates = next((
                        at for name, _, at in iterateInstances(ttFont, base)
                        if name == font.postScriptName
                    ), None)
                    if coordinates is None:
                        return UNDETERMINED
                    variation = FontVariation(ttFont, coordinates)
            for tag in heldTables:
                if tag in ttFont:
                    ttFont[tag]
            return FontReader(
                ttFont, ttFont["head"].unitsPerEm, ttFont.getBestCmap() or {},
                variation, findAccentTop(ttFont, coordinates),
            )
    except unreadable:
        return UNDETERMINED


__all__ = ["FontLine", "FontReader", "findFeatureTags", "findFontReader"]
