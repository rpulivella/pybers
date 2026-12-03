# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A cell's style read from `TST.CellStyleArchive`, one frozen object per archive.

A table's `styleTable` holds its cell styles and paragraph styles under one key
space, so only the archive type a key resolves to says which it is. See
findings-09-cell-records.md.

Private. The archive half of the style feature.

Named paragraph and character styles are read here too: the document's stylesheet
holds them, and the theme's preset lists decide which Numbers lists in its style
menus (findings-06-styles.md). The paragraph style a cell or a table section follows,
the named style beneath any variation, is read here as well.
"""

import json
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal

from google.protobuf import text_format
from google.protobuf.message import Message

from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSSArchives_pb2 as tss
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.index import ArchiveIndex, findRoot
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId
from pybers.color._archive import readColor
from pybers.color.colors import findShortestDecimal
from pybers.errors import ReadError, composeFault, nothingRead
from pybers.style.cells import (
    CellStyle,
    CellStylePaddingSides,
    CellStyleTextWrap,
    CellStyleVerticalAlign,
    numbersCellStyle,
    updateCellStyles,
)
from pybers.style.fills import Fill, FillGradient, FillImage, FillNone
from pybers.style.strokes import (
    Stroke,
    StrokeBrush,
    StrokeCap,
    StrokeDash,
    StrokeEmpty,
    StrokeFrame,
    StrokeJoin,
    StrokePattern,
    StrokePatterned,
    StrokeSolid,
)
from pybers.style.typography import (
    CharacterStyle,
    CharacterStyleNamed,
    DocumentStyles,
    ParagraphStyle,
    ParagraphStyleApplied,
    ParagraphStyleNamed,
    TextAlign,
    TextLineHeight,
    TextLineHeightMode,
    TypefaceWeight,
    resolveParagraphStyle,
)
from pybers.typeface.fonts import TypefaceSlant

# By stored value, the three the inspector offers; the shared text frame's justify, 3,
# is never a cell's.
verticalAligns: tuple[CellStyleVerticalAlign, ...] = (
    CellStyleVerticalAlign.TOP, CellStyleVerticalAlign.MIDDLE,
    CellStyleVerticalAlign.BOTTOM,
)


def readFill(archive: tsd.FillArchive) -> Fill:
    """Return the fill an archive holds, an empty one being no fill."""
    if archive.HasField("color"):
        return readColor(archive.color)
    if archive.HasField("gradient"):
        return FillGradient()
    if archive.HasField("image"):
        return FillImage()
    return FillNone()


strokeCaps: tuple[StrokeCap, ...] = (StrokeCap.BUTT, StrokeCap.ROUND, StrokeCap.SQUARE)
strokeJoins: tuple[StrokeJoin, ...] = (
    StrokeJoin.MITER, StrokeJoin.ROUND, StrokeJoin.BEVEL,
)


def readStrokePattern(archive: tsd.StrokeArchive) -> StrokePattern:
    """Return what a stroke draws, a brush, frame or pattern before its stored pattern.

    A brush stores a solid pattern, so trusting the pattern alone misreads it.
    """
    if archive.HasField("smart_stroke"):
        brush = archive.smart_stroke
        seed = brush.random_seed if brush.HasField("random_seed") else None
        return StrokeBrush(name=brush.stroke_name, seed=seed)
    if archive.HasField("frame"):
        return StrokeFrame()
    if archive.HasField("patterned_stroke"):
        return StrokePatterned()
    pattern = archive.pattern
    match pattern.type:
        case tsd.StrokePatternArchive.TSDSolidPattern:
            return StrokeSolid()
        case tsd.StrokePatternArchive.TSDEmptyPattern:
            return StrokeEmpty()
        case tsd.StrokePatternArchive.TSDPattern if 0 < pattern.count <= len(
            pattern.pattern
        ):
            return StrokeDash(
                lengths=tuple(
                    findShortestDecimal(each)
                    for each in pattern.pattern[:pattern.count]
                ),
                phase=findShortestDecimal(pattern.phase),
            )
    raise ReadError(composeFault(
        "A stroke", f"holds pattern type {pattern.type} with {pattern.count} of "
        f"{len(pattern.pattern)} dash lengths live, which pybers does not recognize",
        nothingRead,
    ))


def readStroke(archive: tsd.StrokeArchive) -> Stroke:
    """Return the line a stroke archive holds."""
    if not 0 <= archive.cap < len(strokeCaps):
        raise ReadError(composeFault(
            "A stroke", f"holds line cap {archive.cap}, which pybers does not "
            "recognize", nothingRead,
        ))
    if not 0 <= archive.join < len(strokeJoins):
        raise ReadError(composeFault(
            "A stroke", f"holds line join {archive.join}, which pybers does not "
            "recognize", nothingRead,
        ))
    return Stroke(
        width=findShortestDecimal(archive.width),
        color=readColor(archive.color),
        pattern=readStrokePattern(archive),
        cap=strokeCaps[archive.cap],
        join=strokeJoins[archive.join],
        miterLimit=findShortestDecimal(archive.miter_limit),
    )


def readPadding(archive: tswp.PaddingArchive) -> Decimal | CellStylePaddingSides:
    """Return one length for an even padding, else each side; Numbers omits a zero."""
    sides = tuple(
        findShortestDecimal(side)
        for side in (archive.top, archive.right, archive.bottom, archive.left)
    )
    if len(set(sides)) == 1:
        return sides[0]
    top, right, bottom, left = sides
    return top, right, bottom, left


def readCellStyle(archive: tst.CellStyleArchive) -> CellStyle:
    """Return what a cell style archive states about the box, nothing it inherits."""
    properties = archive.cell_properties
    verticalAlign = None
    if properties.HasField("vertical_alignment"):
        stored = properties.vertical_alignment
        if not 0 <= stored < len(verticalAligns):
            raise ReadError(composeFault(
                "A cell style", f"holds vertical alignment {stored}, and a cell "
                "aligns only top, middle or bottom", nothingRead,
            ))
        verticalAlign = verticalAligns[stored]
    textWrap = None
    if properties.HasField("text_wrap"):
        wraps = properties.text_wrap
        textWrap = CellStyleTextWrap.WRAP if wraps else CellStyleTextWrap.NOWRAP
    return CellStyle(
        background=(
            readFill(properties.cell_fill) if properties.HasField("cell_fill") else None
        ),
        padding=(
            readPadding(properties.padding) if properties.HasField("padding") else None
        ),
        verticalAlign=verticalAlign,
        textWrap=textWrap,
    )


type StyleArchive = (
    tst.CellStyleArchive | tst.TableStyleArchive | tswp.ParagraphStyleArchive
)


def readStyleChain[ArchiveT: (
    tst.CellStyleArchive, tst.TableStyleArchive, tswp.ParagraphStyleArchive
)](
    index: ArchiveIndex, identifier: int, archiveClass: type[ArchiveT]
) -> list[tuple[int, ArchiveT]]:
    """Return a style and each parent it inherits from, nearest first, by identifier.

    The one walk up a style's parents, for every kind of style. A cycle ends it.
    """
    chain: list[tuple[int, ArchiveT]] = []
    seen: set[int] = set()
    while identifier and identifier not in seen:
        seen.add(identifier)
        archive = index.identifierResolve(identifier, archiveClass)
        chain.append((identifier, archive))
        identifier = int(archive.super.parent.identifier)
    return chain


def readVariationChain[ArchiveT: (
    tst.CellStyleArchive, tst.TableStyleArchive, tswp.ParagraphStyleArchive
)](
    index: ArchiveIndex, identifier: int, archiveClass: type[ArchiveT]
) -> tuple[list[ArchiveT], int, ArchiveT]:
    """Return a style's variations, nearest first, then the first style none of them is.
    """
    chain = readStyleChain(index, identifier, archiveClass)
    position = next(
        (at for at, (_, archive) in enumerate(chain) if not archive.super.is_variation),
        len(chain) - 1,
    )
    rootId, root = chain[position]
    return [archive for _, archive in chain[:position]], rootId, root


def readInheritedCellStyle(index: ArchiveIndex, identifier: int) -> CellStyle:
    """Return a style resolved through its parents, each property the nearest stated.

    A property no ancestor states is Numbers' own default, `numbersCellStyle`.
    """
    chain = readStyleChain(index, identifier, tst.CellStyleArchive)
    return updateCellStyles(
        *(readCellStyle(archive) for _, archive in chain), numbersCellStyle
    )


def listStyleEntries(
    index: ArchiveIndex, dataStore: tst.DataStore,
    archiveClass: type[tst.CellStyleArchive] | type[tswp.ParagraphStyleArchive],
) -> list[tst.TableDataList.ListEntry]:
    """Return the entries of a table's `styleTable` holding one kind of style.

    Cell and paragraph styles share one key space, so only the archive type an
    entry resolves to says which it is (findings-09-cell-records.md).
    """
    if not dataStore.HasField("styleTable"):
        return []
    typeId = findArchiveTypeId(archiveClass)
    dataList = index.resolve(dataStore.styleTable, tst.TableDataList)
    return [
        entry for entry in dataList.entries if index.typeOf(entry.reference) == typeId
    ]


def readCellStyles(
    index: ArchiveIndex, dataStore: tst.DataStore
) -> dict[int, CellStyle]:
    """Return each cell style a table's `styleTable` holds, by the key records name."""
    return {
        int(entry.key): readCellStyle(
            index.resolve(entry.reference, tst.CellStyleArchive)
        )
        for entry in listStyleEntries(index, dataStore, tst.CellStyleArchive)
    }


# By stored value, measured in 30-style-align and 105, since Apple documents none.
textAligns: tuple[TextAlign, ...] = (
    TextAlign.LEFT, TextAlign.RIGHT, TextAlign.CENTER, TextAlign.JUSTIFY,
    TextAlign.AUTO,
)
characterFieldsNamed: frozenset[str] = frozenset({
    "font_name", "bold", "italic", "font_size", "font_color",
})
# The archive class of each style kind a reference can point to, by type.
type TextStyleClass = (
    type[tswp.ParagraphStyleArchive] | type[tswp.CharacterStyleArchive]
    | type[tswp.ListStyleArchive]
)
styleClasses: frozendict[int, TextStyleClass] = frozendict({
    findArchiveTypeId(each): each
    for each in (
        tswp.ParagraphStyleArchive, tswp.CharacterStyleArchive, tswp.ListStyleArchive,
    )
})
# Each line spacing mode Numbers' Spacing menu offers, by stored value (findings-04).
spacings = tswp.LineSpacingArchive
lineHeightModes: frozendict[int, TextLineHeightMode] = frozendict({
    spacings.kRelativeLineSpacing: TextLineHeightMode.LINES,
    spacings.kExactLineSpacing: TextLineHeightMode.EXACTLY,
    spacings.kMinimumLineSpacing: TextLineHeightMode.AT_LEAST,
    spacings.kSpaceBetweenLineSpacing: TextLineHeightMode.BETWEEN,
})
paragraphFieldsNamed: frozenset[str] = frozenset({
    "first_line_indent", "left_indent", "right_indent",
})


# Returns the name of the style an identifier specifies, or None if it has none.
type StyleNameFinder = Callable[[int], str | None]


def formatArchiveField(archive: Message, name: str, findName: StyleNameFinder) -> str:
    """Return one archive field as protobuf text, such as `shadow_null: true`.

    A reference is written as the name of the style it specifies, such as
    `list_style: "None"`, because an identifier means nothing outside its own
    document.
    """
    value = getattr(archive, name)
    if isinstance(value, tsp.Reference):
        found = findName(int(value.identifier))
        if found is not None:
            return f"{name}: {json.dumps(found, ensure_ascii=False)}"
    holder = type(archive)()
    holder.MergeFrom(archive)
    for each, _ in archive.ListFields():
        if each.name != name:
            holder.ClearField(each.name)
    return text_format.MessageToString(holder, as_one_line=True)


def listArchiveFields(
    archive: Message, named: frozenset[str], findName: StyleNameFinder
) -> frozendict[str, str]:
    """Return each stored field that no modeled property covers, by field name."""
    return frozendict({
        each.name: formatArchiveField(archive, each.name, findName)
        for each, _ in archive.ListFields() if each.name not in named
    })


def readOptionalDecimal(stated: bool, value: float) -> Decimal | None:
    """Return a stored length as the decimal a person typed, or None when unset."""
    return findShortestDecimal(value) if stated else None


def readTextStyle[StyleT: (CharacterStyle, ParagraphStyle)](
    archive: tswp.CharacterStylePropertiesArchive, findName: StyleNameFinder,
    styleClass: type[StyleT],
) -> StyleT:
    """Return the character properties an archive states, as either kind of style.

    Numbers stores a text color twice, in `font_color` and in a `tsd_fill` of the
    same color. A fill matching `font_color` is therefore read as the color, and any
    other fill is kept as an archive field.
    """
    stated = archive.HasField
    textColor = readColor(archive.font_color) if stated("font_color") else None
    named = characterFieldsNamed
    if stated("tsd_fill") and readFill(archive.tsd_fill) == textColor:
        named = named | {"tsd_fill"}
    return styleClass(
        font=archive.font_name if stated("font_name") else None,
        fontWeight=(
            (TypefaceWeight.BOLD if archive.bold else TypefaceWeight.NORMAL)
            if stated("bold") else None
        ),
        fontSlant=(
            (TypefaceSlant.ITALIC if archive.italic else TypefaceSlant.NORMAL)
            if stated("italic") else None
        ),
        fontSize=readOptionalDecimal(stated("font_size"), archive.font_size),
        textColor=textColor,
        archiveFields=listArchiveFields(archive, named, findName),
    )


def readCharacterStyle(
    archive: tswp.CharacterStyleArchive, findName: StyleNameFinder
) -> CharacterStyle:
    """Return the properties a character style archive states, excluding inherited ones.
    """
    return readTextStyle(archive.char_properties, findName, CharacterStyle)


def readLineHeight(
    paragraph: tswp.ParagraphStylePropertiesArchive,
) -> TextLineHeight | None:
    """Return a paragraph's line spacing, or None when it is kept as an archive field.

    A spacing is modeled only when it holds one mode Numbers' Spacing menu offers,
    with its amount and nothing else. Any other spacing, including an empty one, is
    kept as an archive field.
    """
    if not paragraph.HasField("line_spacing"):
        return None
    spacing = paragraph.line_spacing
    mode = lineHeightModes.get(int(spacing.mode))
    if mode is None or [each.name for each, _ in spacing.ListFields()] not in (
        ["amount"], ["mode", "amount"],
    ):
        return None
    return TextLineHeight(mode, findShortestDecimal(spacing.amount))


def readParagraphStyle(
    archive: tswp.ParagraphStyleArchive, findName: StyleNameFinder
) -> ParagraphStyle:
    """Return the paragraph and character properties a paragraph style archive states.

    An alignment outside the five Numbers offers is kept as an archive field rather
    than guessed.
    """
    paragraph = archive.para_properties
    stated = paragraph.HasField
    named = paragraphFieldsNamed
    textAlign = None
    if stated("alignment") and 0 <= paragraph.alignment < len(textAligns):
        textAlign = textAligns[paragraph.alignment]
        named = named | {"alignment"}
    lineHeight = readLineHeight(paragraph)
    if lineHeight is not None:
        named = named | {"line_spacing"}
    return replace(
        readTextStyle(archive.char_properties, findName, ParagraphStyle),
        textAlign=textAlign,
        lineHeight=lineHeight,
        indentFirstLine=readOptionalDecimal(
            stated("first_line_indent"), paragraph.first_line_indent
        ),
        indentLeft=readOptionalDecimal(stated("left_indent"), paragraph.left_indent),
        indentRight=readOptionalDecimal(stated("right_indent"), paragraph.right_indent),
        archiveParagraphFields=listArchiveFields(paragraph, named, findName),
    )


def buildStyleNameFinder(index: ArchiveIndex) -> StyleNameFinder:
    """Return what finds the name of the text style an identifier specifies."""

    def findName(identifier: int) -> str | None:
        stored = index.byIdentifier.get(identifier)
        styleClass = styleClasses.get(readArchiveTypeId(stored)) if stored else None
        if styleClass is None:
            return None
        return index.identifierResolve(identifier, styleClass).super.name or None

    return findName


def readAppliedParagraphStyle(
    index: ArchiveIndex, identifier: int, read: dict[int, ParagraphStyleApplied]
) -> ParagraphStyleApplied:
    """Return the named style a paragraph style archive follows and its variation.

    `read` holds each archive already read, so every part specifying one archive
    receives one frozen object. A variation of a variation, which no document Numbers
    made holds, states the nearer variation's properties over the farther's.
    """
    if identifier in read:
        return read[identifier]
    findName = buildStyleNameFinder(index)
    variations, rootId, root = readVariationChain(
        index, identifier, tswp.ParagraphStyleArchive
    )
    variation = None
    for each in reversed(variations):
        variation = resolveParagraphStyle(
            variation or ParagraphStyle(), readParagraphStyle(each, findName)
        )
    applied = ParagraphStyleApplied(root.super.name, variation, rootId)
    read[identifier] = applied
    return applied


def readCellParagraphStyles(
    index: ArchiveIndex, dataStore: tst.DataStore,
    read: dict[int, ParagraphStyleApplied],
) -> dict[int, ParagraphStyleApplied]:
    """Return each paragraph style a table's `styleTable` holds, by its record key."""
    return {
        int(entry.key): readAppliedParagraphStyle(
            index, int(entry.reference.identifier), read
        )
        for entry in listStyleEntries(index, dataStore, tswp.ParagraphStyleArchive)
    }


def readDocumentStyles(index: ArchiveIndex) -> DocumentStyles:
    """Return the named paragraph and character styles a document's stylesheet holds.

    Variations and unnamed styles are excluded. An identifier Numbers leaves in the
    stylesheet after a delete resolves to no archive and is skipped (105e).
    """
    root = findRoot(index)
    theme = index.resolve(root.theme, tn.ThemeArchive)
    presets = theme.super.Extensions[tswp.ThemePresetsArchive.extension]
    listedParagraphs = {each.identifier for each in presets.paragraph_style_presets}
    listedCharacters = {each.identifier for each in presets.character_style_presets}
    paragraphType = findArchiveTypeId(tswp.ParagraphStyleArchive)
    characterType = findArchiveTypeId(tswp.CharacterStyleArchive)
    findName = buildStyleNameFinder(index)
    paragraphs: list[ParagraphStyleNamed] = []
    characters: list[CharacterStyleNamed] = []
    stylesheet = index.resolve(root.stylesheet, tss.StylesheetArchive)
    for reference in stylesheet.styles:
        identifier = int(reference.identifier)
        stored = index.byIdentifier.get(identifier)
        if stored is None:
            continue
        match readArchiveTypeId(stored):
            case typeId if typeId == paragraphType:
                paragraph = index.identifierResolve(
                    identifier, tswp.ParagraphStyleArchive
                )
                if paragraph.super.name and not paragraph.super.is_variation:
                    paragraphs.append(ParagraphStyleNamed(
                        paragraph.super.name, readParagraphStyle(paragraph, findName),
                        identifier in listedParagraphs, identifier,
                        paragraph.override_count,
                    ))
            case typeId if typeId == characterType:
                character = index.identifierResolve(
                    identifier, tswp.CharacterStyleArchive
                )
                if character.super.name and not character.super.is_variation:
                    characters.append(CharacterStyleNamed(
                        character.super.name, readCharacterStyle(character, findName),
                        identifier in listedCharacters, identifier,
                        character.override_count,
                    ))
    return DocumentStyles(tuple(paragraphs), tuple(characters))


__all__ = [
    "buildStyleNameFinder", "readAppliedParagraphStyle", "readCellParagraphStyles",
    "listStyleEntries", "readStyleChain", "readVariationChain",
    "readCharacterStyle", "readDocumentStyles", "readParagraphStyle",
    "readCellStyle", "readCellStyles", "readFill", "readInheritedCellStyle",
    "readPadding", "readStroke", "readStrokePattern",
]
