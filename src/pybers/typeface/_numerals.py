# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Which numeral features a font draws as stated, read from its own tables on this machine.

A font holds one set of digit glyphs per numeral combination it offers, each glyph
carrying its own width, and `lnum`, `onum`, `pnum` and `tnum` substitute one set for
another. Following those substitutions from the ten digits, and reading the widths they
reach and how high they stand, decides a statement. Nothing read here
leaves this module but the features a font fails to draw.

Private. The font feature's read half for numerals, reached by a style's check.
"""

import functools
from collections.abc import Callable, Collection
from pathlib import Path
from statistics import median

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTCollection, TTFont

from pybers.absence import UNDETERMINED
from pybers.typeface._files import openFontFile, postScriptNameId, unreadable

caseTags: tuple[str, str] = ("lnum", "onum")
spacingTags: tuple[str, str] = ("pnum", "tnum")
digits: str = "0123456789"
# How much lower, in ems, a font's oldstyle digits reach than its lining ones at the
# least. Where all reach alike, the feature that changed a digit names its case.
leastDifference: float = 0.05
singleSubstitution: int = 1
extensionSubstitution: int = 7
# Numbers draws Latin text, so its script's default language decides the lookups.
scriptPreference: tuple[str, ...] = ("latn", "DFLT")


def findFontInFile(opened: TTFont | TTCollection, postScriptName: str) -> TTFont | None:
    """Return the font a file holds under a PostScript name, or its only font."""
    fonts = opened.fonts if isinstance(opened, TTCollection) else [opened]
    for each in fonts:
        if each["name"].getDebugName(postScriptNameId) == postScriptName:
            return each
    # A variable font's instance shares its default font's tables.
    return fonts[0] if len(fonts) == 1 else None


def findFeatureLookups(
    ttFont: TTFont, tags: Collection[str], tableTag: str = "GSUB"
) -> dict[str, frozenset[int]]:
    """Return the lookups each feature of `tags` runs, by its tag, for Latin text."""
    table = ttFont[tableTag].table
    if table.ScriptList is None or table.FeatureList is None:
        return {}
    scripts = {
        record.ScriptTag: record.Script for record in table.ScriptList.ScriptRecord
    }
    script = next((scripts[tag] for tag in scriptPreference if tag in scripts), None)
    if script is None or script.DefaultLangSys is None:
        return {}
    records = table.FeatureList.FeatureRecord
    found: dict[str, set[int]] = {}
    for index in script.DefaultLangSys.FeatureIndex:
        record = records[index]
        if record.FeatureTag in tags:
            found.setdefault(record.FeatureTag, set()).update(
                record.Feature.LookupListIndex
            )
    return {tag: frozenset(indices) for tag, indices in found.items()}


def readLookupMappings(ttFont: TTFont, index: int) -> list[dict[str, str]]:
    """Return one lookup's single substitutions, a mapping per subtable in order."""
    lookup = ttFont["GSUB"].table.LookupList.Lookup[index]
    mappings: list[dict[str, str]] = []
    for subtable in lookup.SubTable:
        if lookup.LookupType == extensionSubstitution:
            if subtable.ExtensionLookupType != singleSubstitution:
                continue
            subtable = subtable.ExtSubTable
        elif lookup.LookupType != singleSubstitution:
            continue
        mappings.append(subtable.mapping)
    return mappings


type NumeralStatements = dict[frozenset[str], tuple[str | None, bool]]


@functools.cache
def readNumeralStatements(
    file: Path, postScriptName: str, modified: int, size: int
) -> NumeralStatements | UNDETERMINED:
    """Return, for each statement of numeral features, the case and spacing drawn.

    Cached by the file's modification time and size, so a font replaced on disk is
    read again.
    """
    try:
        with openFontFile(file) as opened:
            ttFont = findFontInFile(opened, postScriptName)
            return UNDETERMINED if ttFont is None else readFontNumerals(ttFont)
    except unreadable:
        return UNDETERMINED


def readFontNumerals(ttFont: TTFont) -> NumeralStatements | UNDETERMINED:
    """Return, for each statement of numeral features, the case and spacing drawn.

    A case no feature decides is None, and a font whose numerals only AAT tables
    decide, or that holds no digits, is `UNDETERMINED`.
    """
    if "morx" in ttFont:
        return UNDETERMINED
    cmap = ttFont.getBestCmap()
    if cmap is None or any(ord(each) not in cmap for each in digits):
        return UNDETERMINED
    glyphs = [cmap[ord(each)] for each in digits]
    features = (
        findFeatureLookups(ttFont, (*caseTags, *spacingTags))
        if "GSUB" in ttFont else {}
    )
    mappings = {
        index: readLookupMappings(ttFont, index)
        for indices in features.values() for index in indices
    }
    widths, tops = ttFont["hmtx"].metrics, readGlyphTops(ttFont)
    statements = [
        frozenset(tag for tag in (case, spacing) if tag is not None)
        for case in (None, *caseTags) for spacing in (None, *spacingTags)
    ]
    substituted = {
        statement: applyNumeralFeatures(glyphs, statement, features, mappings)
        for statement in statements
    }
    defaultCase = findDefaultCase(substituted)
    # Oldstyle digits sit lower, whether a design hangs or shortens them.
    reaches = {
        statement: median(tops(glyph) for glyph in drawn)
        for statement, (drawn, _) in substituted.items()
    }
    oldstyle, lining = min(reaches.values()), max(reaches.values())
    isApart = defaultCase is not None and (
        lining - oldstyle > leastDifference * ttFont["head"].unitsPerEm
    )
    return {
        statement: (
            # The figures decide it, since a font's `pnum` may turn them oldstyle too.
            ("onum" if 2 * reaches[statement] < lining + oldstyle else "lnum")
            if isApart else findDrawnCase(statement, changers, defaultCase),
            len({widths[glyph][0] for glyph in drawn}) == 1,
        )
        for statement, (drawn, changers) in substituted.items()
    }


def readGlyphTops(ttFont: TTFont) -> Callable[[str], float]:
    """Return a lookup of how high a font draws each glyph, in its own units."""
    glyphs = ttFont.getGlyphSet()

    def findTop(glyph: str) -> float:
        pen = BoundsPen(glyphs)
        glyphs[glyph].draw(pen)
        return 0.0 if pen.bounds is None else float(pen.bounds[3])

    return findTop


def applyNumeralFeatures(
    glyphs: list[str], statement: frozenset[str], features: dict[str, frozenset[int]],
    mappings: dict[int, list[dict[str, str]]],
) -> tuple[list[str], frozenset[str]]:
    """Return the digits a statement draws, and the features that changed any of them.

    Lookups run in their list's order, as a shaper runs them, each digit taking the
    first subtable that maps it.
    """
    order = sorted({index for tag in statement for index in features.get(tag, ())})
    drawn = list(glyphs)
    changers: set[str] = set()
    for index in order:
        owners = {tag for tag in statement if index in features.get(tag, ())}
        for position, glyph in enumerate(drawn):
            target = next((
                mapping[glyph] for mapping in mappings[index] if glyph in mapping
            ), glyph)
            if target != glyph:
                drawn[position] = target
                changers |= owners
    return drawn, frozenset(changers)


def findDefaultCase(
    substituted: dict[frozenset[str], tuple[list[str], frozenset[str]]],
) -> str | None:
    """Return the case of a font's own digits, the one `onum` or `lnum` changes."""
    if "onum" in substituted[frozenset({"onum"})][1]:
        return "lnum"
    if "lnum" in substituted[frozenset({"lnum"})][1]:
        return "onum"
    return None


def findDrawnCase(
    statement: frozenset[str], changers: frozenset[str], defaultCase: str | None
) -> str | None:
    """Return the case drawn: a stated feature that changed a digit, else the font's."""
    return next(
        (tag for tag in caseTags if tag in statement and tag in changers), defaultCase
    )


def findUndrawnNumerals(
    file: Path, postScriptName: str, statement: frozenset[str]
) -> frozenset[str] | UNDETERMINED:
    """Return the numeral features of `statement` the font does not draw as stated.

    `UNDETERMINED` where the font cannot be read or its numerals cannot be decided,
    and a case no feature decides is never reported.
    """
    try:
        status = file.stat()
    except OSError:
        return UNDETERMINED
    statements = readNumeralStatements(
        file, postScriptName, status.st_mtime_ns, status.st_size
    )
    if statements is UNDETERMINED:
        return UNDETERMINED
    case, tabular = statements[statement]
    undrawn = {
        tag for tag in statement if tag in caseTags and case is not None and tag != case
    }
    spacing = "tnum" if tabular else "pnum"
    undrawn |= {tag for tag in statement if tag in spacingTags and tag != spacing}
    return frozenset(undrawn)


def findDrawnStatements(
    file: Path, postScriptName: str
) -> tuple[frozenset[str], ...] | UNDETERMINED:
    """Return each statement of one case and one spacing the font draws as stated."""
    undrawn = {
        statement: findUndrawnNumerals(file, postScriptName, statement)
        for statement in (
            frozenset({case, spacing}) for case in caseTags for spacing in spacingTags
        )
    }
    if any(each is UNDETERMINED for each in undrawn.values()):
        return UNDETERMINED
    return tuple(statement for statement, missing in undrawn.items() if not missing)


__all__ = [
    "findDrawnStatements", "findFeatureLookups", "findFontInFile",
    "findUndrawnNumerals", "readFontNumerals", "readLookupMappings",
]
