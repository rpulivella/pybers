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
from pybers.color.colors import Color, findShortestDecimal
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
    INITIAL,
    CharacterStyle,
    CharacterStyleApplied,
    CharacterStyleNamed,
    DocumentStyles,
    FontVariantAat,
    FontVariantEntry,
    FontVariantValue,
    ParagraphStyle,
    ParagraphStyleApplied,
    ParagraphStyleNamed,
    TextAlign,
    TextLineHeight,
    TextLineHeightMode,
    TextTransform,
    TypefaceWeight,
    findFontVariantConflict,
    ligaturesMenuGroups,
    updateTextStyle,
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
    tst.CellStyleArchive, tst.TableStyleArchive, tswp.ParagraphStyleArchive,
    tswp.CharacterStyleArchive,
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
    tst.CellStyleArchive, tst.TableStyleArchive, tswp.ParagraphStyleArchive,
    tswp.CharacterStyleArchive,
)](
    index: ArchiveIndex, identifier: int, archiveClass: type[ArchiveT]
) -> tuple[list[ArchiveT], int, ArchiveT]:
    """Return a style's chain of variations, nearest first, and the style they vary.

    The varied style is the first in the chain that is not itself a variation.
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
        entry for entry in dataList.entries
        if index.referenceTypeFind(entry.reference) == typeId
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
    "font_name", "font_name_null", "bold", "italic", "font_size", "font_color",
    "font_color_null", "font_features", "font_features_null",
})
type FontVariantPair = tuple[int, int]
# The pairs Numbers stores for each value, in the order it stores them. Each pair is the
# selector SFNTLayoutTypes.h (macOS 27.2 SDK) names at the line given, and those
# 05-opentype, 07-text-superscript and 32-named-styles hold are measured there too.
fontVariantPairs: frozendict[
    FontVariantValue, tuple[FontVariantPair, ...]
] = frozendict({
    FontVariantValue.OLDSTYLE_NUMS: ((21, 0),),  # line 365, 05-opentype
    FontVariantValue.LINING_NUMS: ((21, 1),),  # line 366, 05-opentype
    FontVariantValue.TABULAR_NUMS: ((6, 0),),  # line 176, 32-named-styles
    FontVariantValue.PROPORTIONAL_NUMS: ((6, 1),),  # line 177, 05-opentype
    FontVariantValue.STACKED_FRACTIONS: ((11, 1),),  # line 231
    FontVariantValue.DIAGONAL_FRACTIONS: ((11, 2),),  # line 232
    FontVariantValue.SUPER: ((10, 1),),  # line 218, 07-text-superscript
    FontVariantValue.SUB: ((10, 2),),  # line 219, 07-text-superscript
    FontVariantValue.ORDINAL: ((10, 3),),  # line 220, 07-text-superscript
    FontVariantValue.SLASHED_ZERO: ((14, 4),),  # line 255, 05-opentype
    FontVariantValue.SMALL_CAPS: ((37, 1),),  # line 612
    FontVariantValue.PETITE_CAPS: ((37, 2),),  # line 613
    FontVariantValue.ALL_SMALL_CAPS: ((38, 1), (37, 1)),  # lines 623 and 612
    FontVariantValue.ALL_PETITE_CAPS: ((38, 2), (37, 2)),  # lines 624 and 613
    FontVariantValue.COMMON_LIGATURES: ((1, 2),),  # line 103
    FontVariantValue.NO_COMMON_LIGATURES: ((1, 3),),  # line 104, 05-opentype
    FontVariantValue.DISCRETIONARY_LIGATURES: ((1, 4),),  # line 105, 05-opentype
    FontVariantValue.NO_DISCRETIONARY_LIGATURES: ((1, 5),),  # line 106
    FontVariantValue.HISTORICAL_LIGATURES: ((1, 20),),  # line 121
    FontVariantValue.NO_HISTORICAL_LIGATURES: ((1, 21),),  # line 122
    FontVariantValue.CONTEXTUAL: ((36, 0),),  # line 597
    FontVariantValue.NO_CONTEXTUAL: ((36, 1),),  # line 598
    FontVariantValue.SWASH: ((36, 2),),  # line 599
    # OpenType hist: type 40 is absent from the header, and 05-opentype measures it.
    FontVariantValue.HISTORICAL_FORMS: ((40, 0),),
    # Stylistic set n is selector 2n, lines 549 to 587; set 3 measured in 05-opentype.
    **{
        FontVariantValue(f"styleset({number})"): ((35, 2 * number),)
        for number in range(1, 21)
    },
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


# Each value by the one pair it stores, and those storing two pairs by the pair kept.
fontVariantByPair: frozendict[FontVariantPair, FontVariantValue] = frozendict({
    pairs[0]: value for value, pairs in fontVariantPairs.items() if len(pairs) == 1
})
fontVariantPairedValues: tuple[
    tuple[FontVariantValue, FontVariantPair, FontVariantPair], ...
] = tuple(
    (value, *pairs) for value, pairs in fontVariantPairs.items() if len(pairs) == 2
)


def readFontVariant(
    archive: tswp.CharacterStylePropertiesArchive,
) -> tuple[FontVariantEntry, ...] | INITIAL | None:
    """Return the features a style states, in stored order, a pair a value where named.

    Two pairs storing one value, such as `all-small-caps`, read as it at the first
    one's place, in either order. A pair naming no value, or contradicting a value
    stored before it, reads as a `FontVariantAat`, so nothing stored is lost.
    """
    if archive.font_features_null:
        return INITIAL
    if not archive.font_features:
        return None
    stored = [
        (each.feature_type, each.feature_selector) for each in archive.font_features
    ]
    joined: dict[int, FontVariantValue] = {}
    for paired, first, second in fontVariantPairedValues:
        if first in stored and second in stored:
            places = (stored.index(first), stored.index(second))
            joined[min(places)] = paired
            joined[max(places)] = paired
    entries: list[FontVariantEntry] = []
    for place, pair in enumerate(stored):
        value = joined.get(place, fontVariantByPair.get(pair))
        if value is not None and value in entries and place in joined:
            continue
        if value is None or findFontVariantConflict([*entries, value]) is not None:
            entries.append(FontVariantAat(*pair))
            continue
        entries.append(value)
    return tuple(entries)


# What Numbers draws for each Ligatures setting that overrules the pairs (112b).
character = tswp.CharacterStylePropertiesArchive
# What each Ligatures menu choice draws whatever the pairs say: the value it draws, and
# the choices it overrides (112b, 115). Use Default leaves every choice to its pairs.
ligaturesDrawn: frozendict[int, tuple[FontVariantValue, frozenset[str]]] = frozendict({
    character.kRequiredLigatures: (
        FontVariantValue.NO_COMMON_LIGATURES, ligaturesMenuGroups,
    ),
    character.kAllLigatures: (
        FontVariantValue.DISCRETIONARY_LIGATURES,
        frozenset({"common-ligatures", "discretionary-ligatures"}),
    ),
})


# Numbers' casing by stored value; Small Caps is synthetic and stays an archive field.
# Title Case is `kTitled` with `capitalization_uses_linguistics` set (113b).
textTransforms: frozendict[int, TextTransform] = frozendict({
    character.kNoCaps: TextTransform.NONE,
    character.kAllCaps: TextTransform.UPPERCASE,
    character.kTitled: TextTransform.CAPITALIZE,
})
# The capital forms and spacing pybers writes beside All Caps, lines 524 and 526.
caseFeatures: tuple[FontVariantAat, ...] = (
    FontVariantAat(33, 0), FontVariantAat(33, 2),
)


def readTextTransform(
    archive: tswp.CharacterStylePropertiesArchive,
) -> TextTransform | None:
    """Return a run's casing, or None when unstated or Numbers' synthetic Small Caps."""
    if not archive.HasField("capitalization"):
        return None
    found = textTransforms.get(int(archive.capitalization))
    if found is TextTransform.CAPITALIZE and archive.capitalization_uses_linguistics:
        return TextTransform.TITLE_CASE
    return found


def removeCaseFeatures(
    fontVariant: tuple[FontVariantEntry, ...] | INITIAL | None,
    textTransform: TextTransform | None,
) -> tuple[FontVariantEntry, ...] | INITIAL | None:
    """Return features without the capital forms All Caps implies, as pybers writes it.

    A list holding nothing else reads as `INITIAL`, since All Caps is all it states.
    """
    if textTransform is not TextTransform.UPPERCASE or not isinstance(
        fontVariant, tuple
    ):
        return fontVariant
    kept = tuple(each for each in fontVariant if each not in caseFeatures)
    return kept or INITIAL


def readDrawnLigatures(
    archive: tswp.CharacterStylePropertiesArchive,
    fontVariant: tuple[FontVariantEntry, ...] | INITIAL | None,
) -> tuple[FontVariantEntry, ...] | INITIAL | None:
    """Return the features with their ligatures as Numbers draws them.

    Use None and Use All override the ligature pairs they govern (112b, 115), so the
    value the menu draws takes the place of the first of them, and replaces the rest.
    """
    found = ligaturesDrawn.get(int(archive.ligatures)) if archive.HasField(
        "ligatures"
    ) else None
    if found is None:
        return fontVariant
    drawn, overridden = found
    entries: list[FontVariantEntry] = []
    for each in fontVariant if isinstance(fontVariant, tuple) else ():
        if isinstance(each, FontVariantValue) and each.group in overridden:
            if drawn not in entries:
                entries.append(drawn)
            continue
        entries.append(each)
    if drawn not in entries:
        entries.append(drawn)
    return tuple(entries)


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
    textColor: Color | INITIAL | None = (
        readColor(archive.font_color) if stated("font_color")
        else INITIAL if archive.font_color_null else None
    )
    named = characterFieldsNamed
    textTransform = readTextTransform(archive)
    if textTransform is not None:
        named = named | {"capitalization"}
    if textTransform is TextTransform.TITLE_CASE:
        named = named | {"capitalization_uses_linguistics"}
    fontVariant = removeCaseFeatures(
        readDrawnLigatures(archive, readFontVariant(archive)), textTransform
    )
    if isinstance(fontVariant, tuple) and any(
        isinstance(each, FontVariantValue) and each.group in ligaturesMenuGroups
        for each in fontVariant
    ):
        # A ligature value carries the menu, which the save writes beside it.
        named = named | {"ligatures"}
    if stated("tsd_fill") and readFill(archive.tsd_fill) == textColor:
        named = named | {"tsd_fill"}
    if textColor is INITIAL and archive.tsd_fill_null:
        named = named | {"tsd_fill_null"}
    return styleClass(
        font=(
            archive.font_name if stated("font_name")
            else INITIAL if archive.font_name_null else None
        ),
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
        textTransform=textTransform,
        fontVariant=fontVariant,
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
) -> TextLineHeight | INITIAL | None:
    """Return a paragraph's line spacing, or None when it is kept as an archive field.

    A spacing is modeled only when it holds one mode Numbers' Spacing menu offers,
    with its amount and nothing else. Any other spacing, including an empty one, is
    kept as an archive field.
    """
    if not paragraph.HasField("line_spacing"):
        return INITIAL if paragraph.line_spacing_null else None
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
        named = named | {"line_spacing", "line_spacing_null"}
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


def readVariationStated[
    ArchiveT: (tswp.ParagraphStyleArchive, tswp.CharacterStyleArchive),
    StyleT: (ParagraphStyle, CharacterStyle),
](
    index: ArchiveIndex, identifier: int, archiveClass: type[ArchiveT],
    readStyle: Callable[[ArchiveT, StyleNameFinder], StyleT], styleClass: type[StyleT],
) -> tuple[str, StyleT | None, int]:
    """Return the named style a stored text style follows, its variation, and its id.

    A variation of a variation, which no document Numbers made contains, states the
    nearer variation's properties over the farther's.
    """
    findName = buildStyleNameFinder(index)
    variations, rootId, root = readVariationChain(index, identifier, archiveClass)
    variation: StyleT | None = None
    for each in reversed(variations):
        variation = updateTextStyle(
            variation or styleClass(), readStyle(each, findName), flagsInherited=True
        )
    if variation is not None and (
        variation.fontVariant == readStyle(root, findName).fontVariant
    ):
        # A variation restates its named style's features to add case forms.
        variation = replace(variation, fontVariant=None)
    return root.super.name, variation, rootId


def readAppliedParagraphStyle(
    index: ArchiveIndex, identifier: int, read: dict[int, ParagraphStyleApplied]
) -> ParagraphStyleApplied:
    """Return the named style a stored paragraph style follows, and its variation.

    `read` caches each stored style already read, so every part pointing at one gets
    the same frozen object.
    """
    if identifier not in read:
        read[identifier] = ParagraphStyleApplied(*readVariationStated(
            index, identifier, tswp.ParagraphStyleArchive, readParagraphStyle,
            ParagraphStyle,
        ))
    return read[identifier]


def readAppliedCharacterStyle(
    index: ArchiveIndex, identifier: int, read: dict[int, CharacterStyleApplied]
) -> CharacterStyleApplied:
    """Return the named style a stored character style follows, and its variation.

    `read` caches each stored style already read, as for a paragraph style.
    """
    if identifier not in read:
        read[identifier] = CharacterStyleApplied(*readVariationStated(
            index, identifier, tswp.CharacterStyleArchive, readCharacterStyle,
            CharacterStyle,
        ))
    return read[identifier]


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
    "buildStyleNameFinder", "readAppliedCharacterStyle", "readAppliedParagraphStyle",
    "readCellParagraphStyles",
    "listStyleEntries", "readStyleChain", "readVariationChain",
    "readCharacterStyle", "readDocumentStyles", "readParagraphStyle",
    "readCellStyle", "readCellStyles", "readFill", "readInheritedCellStyle",
    "readPadding", "readStroke", "readStrokePattern",
]
