# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The features a font can draw, read from its own tables and named as a style states them.

An OpenType font's GSUB tags reach the AAT pairs Numbers stores through the mapping
CoreText applies, which offered exactly these pairs for Avenir Next, STIX Two Text and
Iowan Old Style on 10 December 2026. An AAT font lists its pairs in its `feat` table.
Numerals follow what the font draws, as PYB-332 reads them, rather than its tags.

Private. The font feature's read half for features, reached by `findTypefaceFeatures`.
"""

import functools
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont

from pybers.absence import UNDETERMINED
from pybers.style.typography import (
    FontVariantAat,
    FontVariantEntry,
    FontVariantPair,
    FontVariantValue,
    fontVariantPairs,
    numeralTags,
)
from pybers.typeface._files import openFontFile, unreadable
from pybers.typeface._numerals import (
    NumeralStatements,
    caseTags,
    findFeatureLookups,
    findFontInFile,
    readFontNumerals,
    readLookupMappings,
)
from pybers.typeface.features import TypefaceFeatures, TypefaceStyleset
from pybers.typeface.fonts import TypefaceFont

# Each GSUB tag's AAT pairs as CoreText maps them, SFNTLayoutTypes.h naming each, and
# an off pair only where a CSS keyword names it.
tagPairs: frozendict[str, tuple[FontVariantPair, ...]] = frozendict({
    "liga": ((1, 2), (1, 3)), "dlig": ((1, 4), (1, 5)), "clig": ((1, 18),),
    "hlig": ((1, 20), (1, 21)),
    "tnum": ((6, 0),), "pnum": ((6, 1),),
    "sups": ((10, 1),), "subs": ((10, 2),), "ordn": ((10, 3),), "sinf": ((10, 4),),
    "afrc": ((11, 1),), "frac": ((11, 2),),
    "zero": ((14, 4),),
    "titl": ((19, 4),),
    "onum": ((21, 0),), "lnum": ((21, 1),),
    "case": ((33, 0),), "cpsp": ((33, 2),),
    "calt": ((36, 0), (36, 1)), "swsh": ((36, 2),), "cswh": ((36, 4),),
    "smcp": ((37, 1),), "pcap": ((37, 2),), "c2sc": ((38, 1),), "c2pc": ((38, 2),),
    "hist": ((40, 0),),
    **{f"ss{number:02}": ((35, 2 * number),) for number in range(1, 21)},
})
# Every pair a CSS keyword names, so an off pair no keyword names is left unlisted.
namedPairs: frozenset[FontVariantPair] = frozenset(
    pair for pairs in fontVariantPairs.values() for pair in pairs
)
stylesetType: int = 35
# `aalt` is CoreText's Alternates, a selector per alternate, 0 being none.
alternatesTag: str = "aalt"
alternatesType: int = 17
alternateSubstitution: int = 3
extensionSubstitution: int = 7
# `feat` marks a type whose selectors exclude each other; any other is on and off.
exclusiveFlag: int = 0x8000
# The marks a `case` feature may raise to capital height (findings-04-text.md).
caseMarks: str = "()[]{}-–—«»‹›¡¿@·"


def findTypefaceFeatures(font: TypefaceFont) -> TypefaceFeatures | UNDETERMINED:
    """Return the features a font can draw, `UNDETERMINED` where its file is unread.

    The one reader of a font's features, which a style's check and `pybers show` reach.
    """
    file = Path(font.file)
    try:
        status = file.stat()
    except OSError:
        return UNDETERMINED
    return readFileFeatures(
        file, font.postScriptName, status.st_mtime_ns, status.st_size
    )


@functools.cache
def readFileFeatures(
    file: Path, postScriptName: str, modified: int, size: int
) -> TypefaceFeatures | UNDETERMINED:
    """Return one font's features from its file, cached by its time and size."""
    try:
        with openFontFile(file) as opened:
            ttFont = findFontInFile(opened, postScriptName)
            if ttFont is None:
                return UNDETERMINED
            if "morx" in ttFont:
                return readAatFeatures(ttFont)
            return readOpenTypeFeatures(ttFont)
    except unreadable:
        return UNDETERMINED


def readAatFeatures(ttFont: TTFont) -> TypefaceFeatures:
    """Return an AAT font's features, each pair its `feat` table lists."""
    pairs: list[FontVariantPair] = []
    names: dict[int, str | None] = {}
    if "feat" in ttFont:
        for feature in ttFont["feat"].table.FeatureNames.FeatureName:
            exclusive = bool(feature.FeatureFlags & exclusiveFlag)
            for setting in feature.Settings.Setting:
                selector = setting.SettingValue
                pairs.append((feature.FeatureType, selector))
                if not exclusive and (feature.FeatureType, selector + 1) in namedPairs:
                    pairs.append((feature.FeatureType, selector + 1))
                if feature.FeatureType == stylesetType and selector % 2 == 0:
                    names[selector // 2] = ttFont["name"].getDebugName(
                        setting.SettingNameID
                    )
    caseOffered = (33, 0) in pairs
    return TypefaceFeatures(
        fontVariant=buildFontVariant(frozenset(pairs)),
        stylesets=tuple(
            TypefaceStyleset(number, name) for number, name in sorted(names.items())
        ),
        numerals=UNDETERMINED,
        casePunctuationRaised=UNDETERMINED if caseOffered else None,
    )


def readOpenTypeFeatures(ttFont: TTFont) -> TypefaceFeatures:
    """Return an OpenType font's features, its numerals as the font draws them."""
    records = (
        ttFont["GSUB"].table.FeatureList.FeatureRecord
        if "GSUB" in ttFont and ttFont["GSUB"].table.FeatureList is not None else []
    )
    tags = {record.FeatureTag for record in records}
    pairs = {pair for tag in tags for pair in tagPairs.get(tag, ())}
    pairs |= {
        (alternatesType, selector)
        for selector in range(1, countAlternates(ttFont, records) + 1)
    }
    numerals = buildNumeralValues(readFontNumerals(ttFont))
    if numerals is not UNDETERMINED:
        pairs -= {pair for tag in numeralTags.values() for pair in tagPairs[tag]}
        pairs |= {
            fontVariantPairs[value][0] for drawn in numerals for value in drawn
        }
    return TypefaceFeatures(
        fontVariant=buildFontVariant(frozenset(pairs)),
        stylesets=readStylesetNames(ttFont, records),
        numerals=numerals,
        casePunctuationRaised=(
            findCasePunctuationRaised(ttFont) if "case" in tags else None
        ),
    )


def buildNumeralValues(
    statements: NumeralStatements | UNDETERMINED,
) -> tuple[tuple[FontVariantValue, ...], ...] | UNDETERMINED:
    """Return what a style states for each numeral case and spacing a font draws.

    Both are stated, case first, unless the font draws otherwise once they are: Bitter
    draws oldstyle numerals for `onum` alone. A case no feature decides is omitted,
    since the font's own digits cannot say it.
    """
    if statements is UNDETERMINED:
        return UNDETERMINED
    byTag = {tag: value for value, tag in numeralTags.items()}
    drawn = sorted(set(statements.values()), key=lambda each: (
        -1 if each[0] is None else caseTags.index(each[0]), not each[1]
    ))
    found: list[tuple[FontVariantValue, ...]] = []
    for case, tabular in drawn:
        spacing = "tnum" if tabular else "pnum"
        both = (spacing,) if case is None else (case, spacing)
        if statements[frozenset(both)] != (case, tabular) and (
            statements[frozenset(both[:1])] == (case, tabular)
        ):
            both = both[:1]
        found.append(tuple(byTag[tag] for tag in both))
    return tuple(found)


def buildFontVariant(pairs: frozenset[FontVariantPair]) -> tuple[FontVariantEntry, ...]:
    """Return each value whose pairs a font carries, then each pair no value names.

    Values come in `FontVariantValue`'s order, and pairs by type and selector.
    """
    named = [
        value for value in FontVariantValue
        if all(pair in pairs for pair in fontVariantPairs[value])
    ]
    covered = {pair for value in named for pair in fontVariantPairs[value]}
    return (*named, *(
        FontVariantAat(*pair) for pair in sorted(pairs - covered)
    ))


def countAlternates(ttFont: TTFont, records: list[Any]) -> int:
    """Return the most alternates `aalt` offers one glyph, which CoreText numbers."""
    indices = {
        index for record in records if record.FeatureTag == alternatesTag
        for index in record.Feature.LookupListIndex
    }
    most = 0
    for index in indices:
        lookup = ttFont["GSUB"].table.LookupList.Lookup[index]
        for subtable in lookup.SubTable:
            if lookup.LookupType == extensionSubstitution:
                if subtable.ExtensionLookupType != alternateSubstitution:
                    continue
                subtable = subtable.ExtSubTable
            elif lookup.LookupType != alternateSubstitution:
                continue
            most = max(most, *(len(each) for each in subtable.alternates.values()))
    return most


def readStylesetNames(
    ttFont: TTFont, records: list[Any]
) -> tuple[TypefaceStyleset, ...]:
    """Return each stylistic set a font carries, named by its `FeatureParams`."""
    names: dict[int, str | None] = {}
    for record in records:
        tag = record.FeatureTag
        if not (tag.startswith("ss") and tag[2:].isdigit()) or int(tag[2:]) > 20:
            continue
        params = record.Feature.FeatureParams
        nameId = getattr(params, "UINameID", None)
        name = None if nameId is None else ttFont["name"].getDebugName(nameId)
        names[int(tag[2:])] = names.get(int(tag[2:])) or name
    return tuple(
        TypefaceStyleset(number, name) for number, name in sorted(names.items())
    )


def findCasePunctuationRaised(ttFont: TTFont) -> bool:
    """Report whether `case` substitutes any mark it may raise, for Latin text."""
    cmap = ttFont.getBestCmap() or {}
    marks = {cmap[ord(each)] for each in caseMarks if ord(each) in cmap}
    lookups = findFeatureLookups(ttFont, ("case",)).get("case", frozenset())
    return any(
        mark in mapping for index in lookups
        for mapping in readLookupMappings(ttFont, index) for mark in marks
    )


__all__ = ["findTypefaceFeatures"]
