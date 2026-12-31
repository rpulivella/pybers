# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A cell's style built as a variation, registered in its stylesheet, and pooled.

A variation keeps every property pybers does not model, a border stroke among them,
so replacing a cell's box leaves the rest of its style as it was. Cells whose
variations would match share one entry, as Numbers shares them. See
findings-09-cell-records.md.

This module also writes named paragraph and character styles. It creates, updates
and removes them, and keys and lists a new one the way Numbers does
(findings-06-styles.md).

Private. The archive half of the style feature.
"""

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, Literal, overload

from google.protobuf import text_format
from google.protobuf.message import Message

from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSSArchives_pb2 as tss
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSTStylePropertyArchiving_pb2 as tstStyles
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import decodeRecord
from pybers._persistence.cells import (
    applySlotValue,
    cellStyleSlot,
    findSlotValue,
    paragraphStyleSlot,
)
from pybers._persistence.index import ArchiveIndex, buildUuid, findRoot
from pybers._persistence.metadata import PackageRegistry, buildArchive
from pybers._persistence.pool import EntryPool
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId
from pybers.color._archive import buildColor
from pybers.color.colors import Color
from pybers.errors import WriteError, composeFault, composeRejection, nothingWritten
from pybers.style._read import (
    caseFeatures,
    lineHeightModes,
    listStyleEntries,
    readAppliedParagraphStyle,
    readDocumentStyles,
    styleClasses,
    textAligns,
    textTransforms,
)
from pybers.style._remove import removeStyle
from pybers.style.cells import (
    CellStyle,
    CellStylePaddingSides,
    CellStyleTextWrap,
    CellStyleVerticalAlign,
)
from pybers.style.fills import Fill, FillNone
from pybers.style.strokes import (
    Stroke,
    StrokeCap,
    StrokeDash,
    StrokeEmpty,
    StrokeJoin,
    StrokeSolid,
    strokeDashSlots,
)
from pybers.style.typography import (
    INITIAL,
    CharacterStyle,
    CharacterStyleApplied,
    CharacterStyleNamed,
    DocumentStyles,
    FontVariantValue,
    ParagraphStyle,
    ParagraphStyleApplied,
    ParagraphStyleNamed,
    TextStyleBase,
    TextTransform,
    TypefaceWeight,
    countStatedProperties,
    findFontFlags,
    findStyleFont,
    fontVariantPairs,
    ligaturesMenuGroups,
    noStyleName,
)
from pybers.typeface.fonts import TypefaceSlant

# A variation's identity in its table's pool: its parent and its serialized properties.
type CellStyleKey = tuple[int, bytes]


@dataclass(frozen=True, slots=True)
class ParagraphStyleKey:
    """A paragraph style's identity in its table's pool: its named style and variation.

    A key with no variation is the named style itself, which a record names directly.
    """

    parent: int
    variation: ParagraphStyle | None


type StyleKey = CellStyleKey | ParagraphStyleKey

boxFields: tuple[
    Literal["cell_fill", "padding", "vertical_alignment", "text_wrap"], ...
] = ("cell_fill", "padding", "vertical_alignment", "text_wrap")
verticalAlignValues: frozendict[CellStyleVerticalAlign, int] = frozendict({
    CellStyleVerticalAlign.TOP: 0, CellStyleVerticalAlign.MIDDLE: 1,
    CellStyleVerticalAlign.BOTTOM: 2,
})


type StrokeCapValue = tsd.StrokeArchive.LineCap.ValueType

strokeCapValues: frozendict[StrokeCap, StrokeCapValue] = frozendict({
    StrokeCap.BUTT: tsd.StrokeArchive.ButtCap,
    StrokeCap.ROUND: tsd.StrokeArchive.RoundCap,
    StrokeCap.SQUARE: tsd.StrokeArchive.SquareCap,
})
strokeJoinValues: frozendict[StrokeJoin, tsd.LineJoin.ValueType] = frozendict({
    StrokeJoin.MITER: tsd.MiterJoin, StrokeJoin.ROUND: tsd.RoundJoin,
    StrokeJoin.BEVEL: tsd.BevelJoin,
})


def buildStroke(stroke: Stroke) -> tsd.StrokeArchive:
    """Return the archive a solid, dashed or empty stroke is stored as.

    Numbers states all six dash slots on every pattern, zero beyond `count`, and a
    brush, frame or patterned stroke is carried as read rather than built.
    """
    pattern = tsd.StrokePatternArchive(phase=0, count=0)
    match stroke.pattern:
        case StrokeSolid():
            pattern.type = tsd.StrokePatternArchive.TSDSolidPattern
        case StrokeEmpty():
            pattern.type = tsd.StrokePatternArchive.TSDEmptyPattern
        case StrokeDash(lengths=lengths, phase=phase):
            pattern.type = tsd.StrokePatternArchive.TSDPattern
            pattern.phase = float(phase)
            pattern.count = len(lengths)
        case other:
            raise WriteError(composeRejection(
                f"A {other.patternType} stroke", "is read and carried, and writing "
                "one is not supported", notDone=nothingWritten,
            ))
    lengths = stroke.pattern.lengths if isinstance(stroke.pattern, StrokeDash) else ()
    pattern.pattern.extend(
        [float(each) for each in lengths] + [0.0] * (strokeDashSlots - len(lengths))
    )
    return tsd.StrokeArchive(
        color=buildColor(stroke.color), width=float(stroke.width),
        cap=strokeCapValues[stroke.cap], join=strokeJoinValues[stroke.join],
        miter_limit=float(stroke.miterLimit), pattern=pattern,
    )


def addStyles(
    index: ArchiveIndex, registry: PackageRegistry, stylesheetId: int,
    styles: Sequence[tuple[int, Message]], children: Sequence[tuple[int, int]],
) -> None:
    """Register created styles in their stylesheet, each child under its parent."""
    stylesheet = index.resolve(
        tsp.Reference(identifier=stylesheetId), tss.StylesheetArchive
    )
    componentId = registry.component(stylesheetId)
    for identifier, body in styles:
        archive = buildArchive(identifier, body, weak={stylesheetId})
        registry.archiveAdd(componentId, archive, body)
        stylesheet.styles.add(identifier=identifier)
        registry.objectUuidAdd(componentId, identifier, buildUuid())
    for parent, child in children:
        entry = next(
            (
                entry for entry in stylesheet.parent_to_children_style_map
                if entry.parent.identifier == parent
            ),
            None,
        )
        if entry is None:
            entry = stylesheet.parent_to_children_style_map.add()
            entry.parent.identifier = parent
        entry.children.add(identifier=child)
    references = registry.strongReferencesRead(stylesheetId)
    references.extend(
        identifier for identifier, _ in styles if identifier not in references
    )
    registry.archiveSet(stylesheetId, stylesheet, references)


def applyFill(fill: tsd.FillArchive, background: Fill) -> None:
    """Write a color, or no fill, over a cell's or a shape's fill."""
    fill.Clear()
    match background:
        case Color() as color:
            fill.color.CopyFrom(buildColor(color))
        case FillNone():
            fill.SetInParent()
        case other:
            raise WriteError(composeFault(
                f"A {other.fillType} fill", "reached the writer unjudged",
                nothingWritten,
            ))


def applyPadding(
    box: tswp.PaddingArchive, padding: Decimal | CellStylePaddingSides
) -> None:
    """Write one length over every side of a cell's or a shape's padding."""
    if isinstance(padding, tuple):
        raise WriteError(composeFault(
            f"A padding of {len(padding)} sides", "reached the writer unjudged",
            nothingWritten,
        ))
    box.Clear()
    box.SetInParent()
    # Numbers omits a side of zero, as `31-style-inset-2pt` stores 0pt.
    side = float(padding)
    if side:
        box.left = box.top = box.right = box.bottom = side


def buildCellProperties(
    cellStyle: CellStyle, carried: tstStyles.CellStylePropertiesArchive
) -> tstStyles.CellStylePropertiesArchive:
    """Return a variation's properties: the box a cell asked for, the rest carried."""
    properties = tstStyles.CellStylePropertiesArchive()
    properties.CopyFrom(carried)
    for name in boxFields:
        properties.ClearField(name)
    if cellStyle.background is not None:
        applyFill(properties.cell_fill, cellStyle.background)
    if cellStyle.padding is not None:
        applyPadding(properties.padding, cellStyle.padding)
    if cellStyle.verticalAlign is not None:
        properties.vertical_alignment = verticalAlignValues[cellStyle.verticalAlign]
    if cellStyle.textWrap is not None:
        properties.text_wrap = cellStyle.textWrap is CellStyleTextWrap.WRAP
    return properties


def applyStyleHeader(
    header: tss.StyleArchive, stylesheetId: int, parent: int | None
) -> None:
    """Place a built style in its stylesheet and, as a variation, under `parent`.

    The one place a variation is marked, since Numbers reads `is_variation` and the
    parent together.
    """
    if parent is not None:
        header.parent.identifier = parent
        header.is_variation = True
    header.stylesheet.identifier = stylesheetId


def buildCellStyleArchive(
    stylesheetId: int, properties: tstStyles.CellStylePropertiesArchive,
    parent: int | None = None,
) -> tst.CellStyleArchive:
    """Return a cell style holding these properties, a variation of `parent` if given.

    The one place a cell style is built. Its `override_count` is how many
    properties it states, since Numbers ignores the properties of a style whose count
    says it states none, as findings-06 measured.
    """
    style = tst.CellStyleArchive(override_count=len(properties.ListFields()))
    applyStyleHeader(style.super, stylesheetId, parent)
    style.cell_properties.CopyFrom(properties)
    return style


def readStylePool(
    index: ArchiveIndex, registry: PackageRegistry, store: tst.DataStore
) -> EntryPool[StyleKey]:
    """Return a table's `styleTable`, each variation and paragraph style by identity.

    A cell style that is no variation is counted and never stored, so no cell asking
    for a box shares a section's root.
    """
    dataList = index.resolve(store.styleTable, tst.TableDataList)
    stored: dict[int, StyleKey] = {}
    read: dict[int, ParagraphStyleApplied] = {}
    for entry in listStyleEntries(index, store, tswp.ParagraphStyleArchive):
        applied = readAppliedParagraphStyle(
            index, int(entry.reference.identifier), read
        )
        assert applied._identifier is not None
        stored[int(entry.key)] = ParagraphStyleKey(
            applied._identifier, applied.variation
        )
    for entry in listStyleEntries(index, store, tst.CellStyleArchive):
        style = index.resolve(entry.reference, tst.CellStyleArchive)
        if style.super.is_variation:
            stored[int(entry.key)] = (
                int(style.super.parent.identifier),
                style.cell_properties.SerializeToString(deterministic=True),
            )
    findIdentifier = buildStyleIdentifierFinder(index)

    def writeEntry(entry: tst.TableDataList.ListEntry, key: StyleKey) -> None:
        """Point an entry at the style `key` specifies, a new variation if needed."""
        if isinstance(key, ParagraphStyleKey):
            entry.reference.identifier = buildStyleVariation(
                index, registry, key.parent, key.variation, findIdentifier
            )
            return
        parent, serialized = key
        parentStyle = index.identifierResolve(parent, tst.CellStyleArchive)
        stylesheetId = int(parentStyle.super.stylesheet.identifier)
        properties = tstStyles.CellStylePropertiesArchive.FromString(serialized)
        identifier = registry.identifierBuild()
        addStyles(
            index, registry, stylesheetId,
            [(identifier, buildCellStyleArchive(stylesheetId, properties, parent))],
            [(parent, identifier)],
        )
        entry.reference.identifier = identifier

    return EntryPool(dataList=dataList, noun="style", write=writeEntry, stored=stored)


def buildStyleVariation(
    index: ArchiveIndex, registry: PackageRegistry, parent: int,
    variation: ParagraphStyle | CharacterStyle | None,
    findIdentifier: StyleIdentifierFinder,
) -> int:
    """Return the id of a new variation of a named style, or the style's own id.

    A variation states only its overrides and counts them, as in `32-named-styles`.
    A new variation never edits one that other parts use. It is built from the model,
    so a variation Numbers wrote is written back with the flags it stated.
    """
    if variation is None:
        return parent
    named: tswp.ParagraphStyleArchive | tswp.CharacterStyleArchive
    style: tswp.ParagraphStyleArchive | tswp.CharacterStyleArchive
    if isinstance(variation, ParagraphStyle):
        named = index.identifierResolve(parent, tswp.ParagraphStyleArchive)
        style = tswp.ParagraphStyleArchive()
    else:
        named = index.identifierResolve(parent, tswp.CharacterStyleArchive)
        style = tswp.CharacterStyleArchive()
    stylesheetId = int(named.super.stylesheet.identifier)
    style.override_count = countStatedProperties(variation)
    applyStyleHeader(style.super, stylesheetId, parent)
    applyTextStyle(
        variation, style.char_properties, findIdentifier, named.char_properties
    )
    if isinstance(style, tswp.ParagraphStyleArchive):
        assert isinstance(variation, ParagraphStyle)
        applyParagraphStyle(variation, style.para_properties, findIdentifier)
    identifier = registry.identifierBuild()
    addStyles(index, registry, stylesheetId, [(identifier, style)],
              [(parent, identifier)])
    return identifier


def isStoredVariation(
    index: ArchiveIndex, identifier: int,
    styleClass: type[tswp.ParagraphStyleArchive] | type[tswp.CharacterStyleArchive],
) -> bool:
    """Report whether a stored paragraph or character style is a variation."""
    stored = (
        index.identifierResolve(identifier, tswp.ParagraphStyleArchive)
        if styleClass is tswp.ParagraphStyleArchive
        else index.identifierResolve(identifier, tswp.CharacterStyleArchive)
    )
    return bool(stored.super.is_variation)


def findNamedStyleIdentifier(
    index: ArchiveIndex, applied: ParagraphStyleApplied | CharacterStyleApplied
) -> int:
    """Return the id of the named style a part follows, a paragraph's or a span's.

    The id the style was read with is used while the document still has it, since a
    rename keeps the id. Otherwise the style is found by its name.
    """
    styleClass = (
        tswp.ParagraphStyleArchive if isinstance(applied, ParagraphStyleApplied)
        else tswp.CharacterStyleArchive
    )
    known = applied._identifier
    if known is not None and known in index.byIdentifier and readArchiveTypeId(
        index.byIdentifier[known]
    ) == findArchiveTypeId(styleClass) and not isStoredVariation(
        index, known, styleClass
    ):
        return known
    found = buildStyleIdentifierFinder(index)(styleClass, applied.name)
    if found is None:
        kind = "paragraph" if styleClass is tswp.ParagraphStyleArchive else "character"
        raise WriteError(composeRejection(
            f"The {kind} style {applied.name!r}", "is not a named style this "
            "document holds", notDone=nothingWritten,
        ))
    return found


def applyCellParagraphStyle(
    index: ArchiveIndex, pool: EntryPool[StyleKey], raw: bytes,
    asked: ParagraphStyleApplied | None,
) -> bytes:
    """Return a record specifying the paragraph style asked, or none."""
    return applyPooledStyle(pool, raw, paragraphStyleSlot, None if asked is None else (
        ParagraphStyleKey(findNamedStyleIdentifier(index, asked), asked.variation)
    ))


def writeStylePool(
    index: ArchiveIndex, registry: PackageRegistry, store: tst.DataStore,
    pool: EntryPool[StyleKey],
) -> None:
    """Write a table's style list, declaring each style it names.

    Numbers loads no style its list leaves undeclared, so it drew none of the fills
    pybers wrote until the list declared them, as `99` showed.
    """
    registry.archiveReferencesSet(store.styleTable.identifier, pool.dataList)


def applyCellStyle(
    index: ArchiveIndex, pool: EntryPool[StyleKey], raw: bytes,
    asked: CellStyle | None, parent: int,
) -> bytes:
    """Return a record specifying a variation of `parent` for the box asked, or none.

    The box replaces the one the record's style holds, every other property carried.
    A record left stating nothing specifies no style.
    """
    previous = findSlotValue(decodeRecord(0, raw), cellStyleSlot)
    entry = None if previous is None else pool.entryFind(previous)
    carried = tstStyles.CellStylePropertiesArchive()
    if entry is not None:
        carried.CopyFrom(
            index.resolve(entry.reference, tst.CellStyleArchive).cell_properties
        )
    properties = buildCellProperties(asked or CellStyle(), carried)
    return applyPooledStyle(pool, raw, cellStyleSlot, (
        (parent, properties.SerializeToString(deterministic=True))
        if properties.ListFields() else None
    ))


def applyPooledStyle(
    pool: EntryPool[StyleKey], raw: bytes, slot: tuple[int, int], key: StyleKey | None
) -> bytes:
    """Return a record whose style slot names the pooled entry for `key`, or nothing.

    The one place a record's style changes, so the entry it named is released and a
    match is shared alike for a cell's box and its text.
    """
    previous = findSlotValue(decodeRecord(0, raw), slot)
    if key is None:
        if previous is not None:
            pool.release(previous)
        return applySlotValue(raw, slot, None)
    return applySlotValue(raw, slot, pool.keySet(key, previous))


# The key of a named paragraph style pybers creates, its theme's or a person's.
paragraphStyleKey: str = "text-{}-paragraphstyle"
# The two character styles every Numbers document keys, added with the first one a
# person makes in a document holding none, as 106b-created-character-style-added shows.
noneCharacterKey: str = "character-style-null"
linkCharacterKey: str = "character-style-hyperlink"
referencePattern: re.Pattern[str] = re.compile(r'(\w+): (".*")')
# The archive class each style reference field points to, by field name.
referenceClasses: frozendict[str, type[Message]] = frozendict({
    "list_style": tswp.ListStyleArchive,
    "following_style": tswp.ParagraphStyleArchive,
})

type StyleIdentifierFinder = Callable[[type[Message], str], int | None]


def applyArchiveFields(
    archive: Message, carried: frozendict[str, str],
    findIdentifier: StyleIdentifierFinder,
) -> None:
    """Merge each archive field a style keeps, resolving a style reference by name."""
    for name, text in carried.items():
        found = referencePattern.fullmatch(text)
        if found is not None and name in referenceClasses:
            target = json.loads(found[2])
            identifier = findIdentifier(referenceClasses[name], target)
            if identifier is None:
                raise WriteError(composeRejection(
                    f"The {name} {target!r}", "specifies no style this document "
                    "holds", notDone=nothingWritten,
                ))
            text = f"{name} {{ identifier: {identifier} }}"
        try:
            text_format.Merge(text, archive)
        except text_format.ParseError as exc:
            raise WriteError(composeRejection(
                f"The archive field {name}", f"holds {text!r}, which is not a value it "
                "takes", "Leave the field as pybers read it", nothingWritten,
            )) from exc


def buildStyleIdentifierFinder(index: ArchiveIndex) -> StyleIdentifierFinder:
    """Return what finds a style's archive by its kind and name in the stylesheet."""
    stylesheet = index.resolve(findRoot(index).stylesheet, tss.StylesheetArchive)

    def findIdentifier(styleClass: type[Message], name: str) -> int | None:
        typeId = findArchiveTypeId(styleClass)
        for reference in stylesheet.styles:
            body = index.byIdentifier.get(reference.identifier)
            if body is None or readArchiveTypeId(body) != typeId:
                continue
            resolved: Any = index.resolve(reference, styleClass)
            if resolved.super.name == name:
                return int(reference.identifier)
        return None

    return findIdentifier


def resolveStyleFont[StyleT: (CharacterStyle, ParagraphStyle)](style: StyleT) -> StyleT:
    """Return a style whose bare font name gains both flags, or the style unchanged.

    A flag the run inherits would overrule the font otherwise (findings-04-text.md),
    so the flags come from the typefaces pybers knows. A name nobody knows keeps the
    flags given, and Numbers asks the person to replace the font.
    """
    if not isinstance(style.font, str) or (
        style.fontWeight is not None and style.fontSlant is not None
    ):
        return style
    # Imported here, as the typefaces load the selection engine.
    known = findStyleFont(style)
    if known is None:
        return style
    _, fontWeight, fontSlant = findFontFlags(known, style.fontWeight, style.fontSlant)
    return replace(style, fontWeight=fontWeight, fontSlant=fontSlant)


@overload
def resolveNamedFont(named: ParagraphStyleNamed) -> ParagraphStyleNamed: ...
@overload
def resolveNamedFont(named: CharacterStyleNamed) -> CharacterStyleNamed: ...
@overload
def resolveNamedFont(
    named: ParagraphStyleNamed | CharacterStyleNamed,
) -> ParagraphStyleNamed | CharacterStyleNamed: ...
def resolveNamedFont(
    named: ParagraphStyleNamed | CharacterStyleNamed,
) -> ParagraphStyleNamed | CharacterStyleNamed:
    """Return a named style whose bare font name gains both flags, counted."""
    if isinstance(named, ParagraphStyleNamed):
        paragraph = resolveStyleFont(named.properties)
        added = countStatedProperties(paragraph) - countStatedProperties(
            named.properties
        )
        return replace(
            named, properties=paragraph, _overrideCount=named._overrideCount + added
        )
    character = resolveStyleFont(named.properties)
    added = countStatedProperties(character) - countStatedProperties(named.properties)
    return replace(
        named, properties=character, _overrideCount=named._overrideCount + added
    )


def applyTextStyle(
    style: TextStyleBase, archive: tswp.CharacterStylePropertiesArchive,
    findIdentifier: StyleIdentifierFinder,
    inherited: tswp.CharacterStylePropertiesArchive | None = None,
) -> None:
    """Write a style's character properties, its color in both fields Numbers uses.

    A value and its `*_null` field contradict each other (findings-04-text.md), so
    writing one clears the other. `inherited` is the named style a variation is over.
    """
    applyArchiveFields(archive, style.archiveFields, findIdentifier)
    if style.textTransform is not None:
        titled = style.textTransform is TextTransform.TITLE_CASE
        casing = TextTransform.CAPITALIZE if titled else style.textTransform
        archive.capitalization = (
            tswp.CharacterStylePropertiesArchive.CapitalizationType.ValueType(next(
                stored for stored, each in textTransforms.items() if each is casing
            ))
        )
        if titled:
            archive.capitalization_uses_linguistics = True
        elif style.textTransform is TextTransform.CAPITALIZE:
            archive.ClearField("capitalization_uses_linguistics")
    if style.font is INITIAL:
        archive.ClearField("font_name")
        archive.font_name_null = True
    elif style.font is not None:
        archive.ClearField("font_name_null")
        archive.font_name = style.font
    if style.fontWeight is not None:
        archive.bold = style.fontWeight is TypefaceWeight.BOLD
    if style.fontSlant is not None:
        archive.italic = style.fontSlant is not TypefaceSlant.NORMAL
    if style.fontSize is not None:
        archive.font_size = float(style.fontSize)
    if style.letterSpacing is not None:
        archive.tracking = float(style.letterSpacing.scaleb(-2))
    if style.baselineShift is not None:
        archive.baseline_shift = float(style.baselineShift)
    if style.textColor is INITIAL:
        for field in ("font_color", "tsd_fill"):
            archive.ClearField(field)
        archive.font_color_null = True
        archive.tsd_fill_null = True
    elif style.textColor is not None:
        archive.ClearField("font_color_null")
        archive.ClearField("tsd_fill_null")
        archive.font_color.CopyFrom(buildColor(style.textColor))
        archive.tsd_fill.color.CopyFrom(buildColor(style.textColor))
    applyFontVariant(style, archive)
    if style.textTransform is TextTransform.UPPERCASE:
        applyCaseFeatures(style, archive, inherited)


def applyCaseFeatures(
    style: TextStyleBase, archive: tswp.CharacterStylePropertiesArchive,
    inherited: tswp.CharacterStylePropertiesArchive | None,
) -> None:
    """Write the capital forms and spacing All Caps needs beside the features stated.

    A variation's list replaces its named style's (114-initial-and-lists-probe), so a
    variation stating no features restates its named style's before adding these.
    """
    if style.fontVariant is None and inherited is not None:
        archive.font_features.extend(inherited.font_features)
    archive.font_features_null = False
    held = {
        (each.feature_type, each.feature_selector) for each in archive.font_features
    }
    for pair in caseFeatures:
        if (pair.featureType, pair.featureSelector) not in held:
            archive.font_features.add(
                feature_type=pair.featureType, feature_selector=pair.featureSelector
            )


def applyFontVariant(
    style: TextStyleBase, archive: tswp.CharacterStylePropertiesArchive
) -> None:
    """Write a style's features as the pairs Numbers stores, or as set to none.

    Numbers writes `font_features_null` false beside a value and true alone
    (findings-04-text.md), so writing one sets the flag to match.
    """
    if style.fontVariant is None:
        return
    archive.ClearField("font_features")
    if style.fontVariant is INITIAL:
        archive.font_features_null = True
        return
    archive.font_features_null = False
    if any(
        isinstance(each, FontVariantValue) and each.group in ligaturesMenuGroups
        for each in style.fontVariant
    ):
        # Use Default leaves every ligature to its pairs, which Use None or Use All
        # inherited from a named style would override (115).
        archive.ligatures = tswp.CharacterStylePropertiesArchive.kStandardLigatures
    for entry in style.fontVariant:
        pairs = (
            fontVariantPairs[entry] if isinstance(entry, FontVariantValue)
            else ((entry.featureType, entry.featureSelector),)
        )
        for featureType, featureSelector in pairs:
            archive.font_features.add(
                feature_type=featureType, feature_selector=featureSelector
            )


def findFreeParagraphStyleKey(keys: set[str]) -> str:
    """Return the lowest-numbered paragraph style key a stylesheet does not hold."""
    return next(
        paragraphStyleKey.format(number) for number in range(len(keys) + 1)
        if paragraphStyleKey.format(number) not in keys
    )


def buildParagraphStyleArchive(
    named: ParagraphStyleNamed, stylesheetId: int, key: str,
    findIdentifier: StyleIdentifierFinder,
) -> tswp.ParagraphStyleArchive:
    """Return a new root archive for a named paragraph style, keyed as a person's is."""
    named = resolveNamedFont(named)
    style = tswp.ParagraphStyleArchive(override_count=named._overrideCount)
    style.super.name = named.name
    style.super.style_identifier = key
    style.super.stylesheet.identifier = stylesheetId
    applyTextStyle(named.properties, style.char_properties, findIdentifier)
    applyParagraphStyle(named.properties, style.para_properties, findIdentifier)
    return style


def applyParagraphStyle(
    properties: ParagraphStyle, paragraph: tswp.ParagraphStylePropertiesArchive,
    findIdentifier: StyleIdentifierFinder,
) -> None:
    """Write a style's paragraph properties in the encoding Numbers uses."""
    applyArchiveFields(paragraph, properties.archiveParagraphFields, findIdentifier)
    if properties.lineHeight is INITIAL:
        paragraph.ClearField("line_spacing")
        paragraph.line_spacing_null = True
    elif properties.lineHeight is not None:
        paragraph.ClearField("line_spacing_null")
        stored = next(
            value for value, mode in lineHeightModes.items()
            if mode is properties.lineHeight.mode
        )
        spacing = paragraph.line_spacing
        spacing.mode = tswp.LineSpacingArchive.LineSpacingModeType.ValueType(stored)
        spacing.amount = float(properties.lineHeight.amount)
    if properties.textAlign is not None:
        paragraph.alignment = (
            tswp.ParagraphStylePropertiesArchive.TextAlignmentType.ValueType(
                textAligns.index(properties.textAlign)
            )
        )
    for field, length in (
        ("first_line_indent", properties.indentFirstLine),
        ("left_indent", properties.indentLeft),
        ("right_indent", properties.indentRight),
        ("space_before", properties.spaceBefore),
        ("space_after", properties.spaceAfter),
    ):
        if length is not None:
            setattr(paragraph, field, float(length))


def buildCharacterStyleArchive(
    name: str, overrideCount: int, stylesheetId: int, key: str | None = None
) -> tswp.CharacterStyleArchive:
    """Return an empty root archive for a named character style.

    An `override_count` of zero is omitted, as Numbers omits it on `None` (99b).
    """
    style = tswp.CharacterStyleArchive()
    if overrideCount:
        style.override_count = overrideCount
    style.super.name = name
    if key is not None:
        style.super.style_identifier = key
    style.super.stylesheet.identifier = stylesheetId
    return style


def buildNumbersCharacterStyles(
    stylesheetId: int,
) -> tuple[tuple[str, tswp.CharacterStyleArchive], ...]:
    """Return the archives of `None` and `Link` by key, as every Numbers document has.

    They match 106b-created-character-style-added: `None` states nothing, and `Link`
    states only an underline.
    """
    none = buildCharacterStyleArchive(noStyleName, 0, stylesheetId, noneCharacterKey)
    link = buildCharacterStyleArchive("Link", 1, stylesheetId, linkCharacterKey)
    link.char_properties.underline = (
        tswp.CharacterStylePropertiesArchive.kSingleUnderline
    )
    return (noneCharacterKey, none), (linkCharacterKey, link)


def updateNamedStyles(
    held: Sequence[ParagraphStyleNamed | CharacterStyleNamed], stored: DocumentStyles,
    index: ArchiveIndex, registry: PackageRegistry,
    findIdentifier: StyleIdentifierFinder,
) -> bool:
    """Rewrite each named style whose archive differs from the model, reporting any.

    A rename changes only the name, as Numbers does (105b to 105d). A property
    change rewrites the properties of the existing archive, which keeps its key and
    its place in the menus.
    """
    readBack: list[ParagraphStyleNamed | CharacterStyleNamed] = [
        *stored.paragraphStyles, *stored.characterStyles,
    ]
    previous = {each._identifier: each for each in readBack}
    updated = False
    for named in held:
        was = None if named._identifier is None else previous.get(named._identifier)
        if was is None or named._identifier is None or (
            was == named and was._overrideCount == named._overrideCount
        ):
            continue
        identifier = named._identifier
        changed = was.properties != named.properties
        named = resolveNamedFont(named)
        style: tswp.ParagraphStyleArchive | tswp.CharacterStyleArchive
        if isinstance(named, ParagraphStyleNamed):
            style = index.identifierResolve(identifier, tswp.ParagraphStyleArchive)
        else:
            style = index.identifierResolve(identifier, tswp.CharacterStyleArchive)
        style.super.name = named.name
        if changed:
            style.ClearField("char_properties")
            applyTextStyle(named.properties, style.char_properties, findIdentifier)
            if isinstance(style, tswp.ParagraphStyleArchive):
                assert isinstance(named.properties, ParagraphStyle)
                style.ClearField("para_properties")
                applyParagraphStyle(
                    named.properties, style.para_properties, findIdentifier
                )
        if named._overrideCount:
            style.override_count = named._overrideCount
        else:
            style.ClearField("override_count")
        registry.archiveReferencesSet(identifier, style)
        updated = True
    return updated


def removeNamedStyles(
    removals: Sequence[tuple[int, str | None]], index: ArchiveIndex,
    registry: PackageRegistry, findIdentifier: StyleIdentifierFinder,
) -> bool:
    """Remove each style the model dropped, and return whether any was removed.

    A replacement is found by name after the save creates new styles, so a style
    created in the same session can be the replacement.
    """
    for identifier, replacement in removals:
        styleClass = styleClasses[readArchiveTypeId(index.byIdentifier[identifier])]
        target = None if replacement is None else findIdentifier(
            styleClass, replacement
        )
        removeStyle(index, registry, identifier, target)
    return bool(removals)


def writeNamedStyles(
    styles: DocumentStyles, removals: Sequence[tuple[int, str | None]],
    index: ArchiveIndex, registry: PackageRegistry,
) -> DocumentStyles:
    """Write the model's named styles to the stylesheet, and return them as read back.

    A model style with no archive first adopts an unclaimed archive of the same kind
    and name, which is how a created document's styles meet the package built for
    it. Any other new style is created, keyed and added to its menu, a changed one
    is rewritten, and a removed one is deleted.
    """
    root = findRoot(index)
    stylesheetId = int(root.stylesheet.identifier)
    stylesheet = index.resolve(root.stylesheet, tss.StylesheetArchive)
    stored = readDocumentStyles(index)
    modelStyles: list[ParagraphStyleNamed | CharacterStyleNamed] = [
        *styles.paragraphStyles, *styles.characterStyles,
    ]
    claimed = {
        each._identifier for each in modelStyles if each._identifier is not None
    } | {identifier for identifier, _ in removals}

    def applyIdentifier[NamedT: (ParagraphStyleNamed, CharacterStyleNamed)](
        named: NamedT, held: Sequence[NamedT]
    ) -> NamedT:
        if named._identifier is not None:
            return named
        match = next((
            each for each in held
            if each.name == named.name and each._identifier not in claimed
        ), None)
        if match is None or match._identifier is None:
            return named
        claimed.add(match._identifier)
        return replace(named, _identifier=match._identifier)

    paragraphs = [
        applyIdentifier(each, stored.paragraphStyles) for each in styles.paragraphStyles
    ]
    characters = [
        applyIdentifier(each, stored.characterStyles) for each in styles.characterStyles
    ]

    findIdentifier = buildStyleIdentifierFinder(index)
    updateNamedStyles(
        [*paragraphs, *characters], stored, index, registry, findIdentifier
    )
    if all(each._identifier is not None for each in paragraphs) and all(
        each._identifier is not None for each in characters
    ):
        # Read back always, since creating a table can have added its named style.
        removeNamedStyles(removals, index, registry, findIdentifier)
        return readDocumentStyles(index)

    themeId = int(root.theme.identifier)
    theme = index.resolve(root.theme, tn.ThemeArchive)
    presets = theme.super.Extensions[tswp.ThemePresetsArchive.extension]
    keys = {entry.identifier for entry in stylesheet.identifier_to_style_map}
    created: list[tuple[int, Message]] = []
    for position, named in enumerate(paragraphs):
        if named._identifier is not None:
            continue
        key = findFreeParagraphStyleKey(keys)
        keys.add(key)
        identifier = registry.identifierBuild()
        created.append((identifier, buildParagraphStyleArchive(
            named, stylesheetId, key, findIdentifier
        )))
        stylesheet.identifier_to_style_map.add(
            identifier=key, style=tsp.Reference(identifier=identifier)
        )
        presets.paragraph_style_presets.add(identifier=identifier)
        paragraphs[position] = replace(named, _identifier=identifier)
    newCharacters = [each for each in characters if each._identifier is None]
    if newCharacters:
        for key, style in buildNumbersCharacterStyles(stylesheetId):
            if key in keys:
                continue
            identifier = registry.identifierBuild()
            created.append((identifier, style))
            stylesheet.identifier_to_style_map.add(
                identifier=key, style=tsp.Reference(identifier=identifier)
            )
        listed = list(presets.character_style_presets)
        for position, character in enumerate(characters):
            if character._identifier is not None:
                continue
            identifier = registry.identifierBuild()
            character = resolveNamedFont(character)
            style = buildCharacterStyleArchive(
                character.name, character._overrideCount, stylesheetId
            )
            applyTextStyle(character.properties, style.char_properties, findIdentifier)
            created.append((identifier, style))
            # Numbers places a new character style after the first in its menu.
            listed.insert(min(1, len(listed)), tsp.Reference(identifier=identifier))
            characters[position] = replace(character, _identifier=identifier)
        del presets.character_style_presets[:]
        presets.character_style_presets.extend(listed)
    addStyles(index, registry, stylesheetId, created, [])
    themeReferences = registry.strongReferencesRead(themeId)
    themeReferences.extend(identifier for identifier, _ in created)
    registry.archiveSet(themeId, theme, themeReferences)
    removeNamedStyles(removals, index, registry, findIdentifier)
    # Read back, so the model matches what reopening the document would read.
    return readDocumentStyles(index)


__all__ = [
    "addStyles",
    "applyFill",
    "applyPadding",
    "applyStyleHeader",
    "verticalAlignValues",
    "buildStroke",
    "buildNumbersCharacterStyles",
    "writeNamedStyles",
    "CellStyleKey",
    "ParagraphStyleKey",
    "StyleKey",
    "addStyles",
    "applyStyleHeader",
    "applyCellParagraphStyle",
    "applyCellStyle",
    "buildStyleVariation", "findNamedStyleIdentifier",
    "resolveStyleFont",
    "buildCellProperties",
    "buildCellStyleArchive",
    "readStylePool",
    "writeStylePool",
]
