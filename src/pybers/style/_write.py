#!/usr/bin/env python3
"""\
A cell's style composed as a variation, registered in its stylesheet, and pooled.

A variation keeps every property pybers does not model, a border stroke among them,
so replacing a cell's box leaves the rest of its style as it was. Cells whose
variations would match share one entry, as Numbers shares them. See
findings-09-cell-records.md.

This module also writes named paragraph and character styles. It creates, updates
and removes them, and keys and lists a new one the way Numbers does
(findings-06-styles.md).

Private. The archive half of the style feature.

UPDATES
2026-11-30  Named styles created, updated and removed on save, for PYB-268.
2026-11-23  Every message composed by its shape's composer, for PYB-307.
2026-11-17  A stroke composed as `TSD.StrokeArchive`, for PYB-266.
2026-11-12  Written for PYB-265.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/11/12"

import functools
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import TYPE_CHECKING, Any, Literal, overload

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
from pybers._persistence.cells import applySlotValue, cellStyleSlot, findSlotValue
from pybers._persistence.index import ArchiveIndex, findRoot, generateUuid
from pybers._persistence.metadata import PackageRegistry, composeArchive
from pybers._persistence.pool import EntryPool
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId
from pybers.color._archive import composeColor
from pybers.color.colors import Color
from pybers.errors import WriteError, composeRefusal, nothingWritten
from pybers.style._read import (
    lineHeightModes,
    readDocumentStyles,
    styleClasses,
    textAligns,
)
from pybers.style._remove import removeStyle
from pybers.style.cells import (
    CellStyle,
    CellStyleTextWrap,
    CellStyleVerticalAlign,
)
from pybers.style.fills import FillNone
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
    CharacterStyle,
    CharacterStyleNamed,
    DocumentStyles,
    ParagraphStyle,
    ParagraphStyleNamed,
    TextStyleBase,
    TypefaceWeight,
    countStatedProperties,
    findFontFlags,
)
from pybers.typeface.fonts import TypefaceSlant

if TYPE_CHECKING:
    from pybers.typeface.typefaces import Typefaces

# A variation's identity in its table's pool: its parent and its serialized properties.
type CellStyleKey = tuple[int, bytes]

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


def composeStroke(stroke: Stroke) -> tsd.StrokeArchive:
    """Return the archive a solid, dashed or empty stroke is stored as.

    Numbers states all six dash slots on every pattern, zero beyond `count`, and a
    brush, frame or patterned stroke is carried as read rather than composed.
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
            raise WriteError(composeRefusal(
                f"A {other.patternType} stroke", "is read and carried, and writing "
                "one is not supported", notDone=nothingWritten,
            ))
    lengths = stroke.pattern.lengths if isinstance(stroke.pattern, StrokeDash) else ()
    pattern.pattern.extend(
        [float(each) for each in lengths] + [0.0] * (strokeDashSlots - len(lengths))
    )
    return tsd.StrokeArchive(
        color=composeColor(stroke.color), width=float(stroke.width),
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
    componentId = registry.componentRequire(stylesheetId)
    for identifier, body in styles:
        archive = composeArchive(identifier, body, weak={stylesheetId})
        registry.archiveAdd(componentId, archive, body)
        stylesheet.styles.add(identifier=identifier)
        registry.objectUuidAdd(componentId, identifier, generateUuid())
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
    references = registry.strongReferencesOf(stylesheetId)
    references.extend(
        identifier for identifier, _ in styles if identifier not in references
    )
    registry.archiveReplace(stylesheetId, stylesheet, references)


def composeCellProperties(
    cellStyle: CellStyle, carried: tstStyles.CellStylePropertiesArchive
) -> tstStyles.CellStylePropertiesArchive:
    """Return a variation's properties: the box a cell asked for, the rest carried."""
    properties = tstStyles.CellStylePropertiesArchive()
    properties.CopyFrom(carried)
    for name in boxFields:
        properties.ClearField(name)
    match cellStyle.background:
        case None:
            pass
        case Color() as color:
            properties.cell_fill.color.CopyFrom(composeColor(color))
        case FillNone():
            properties.cell_fill.SetInParent()
        case other:
            raise WriteError(composeRefusal(
                f"A {other.fillType} fill", "is read and carried, and writing one is "
                "not supported", notDone=nothingWritten,
            ))
    padding = cellStyle.padding
    if isinstance(padding, tuple):
        raise WriteError(composeRefusal(
            f"A padding of {len(padding)} sides", "is not supported, since Numbers "
            "offers one length for every side", "Give one length", nothingWritten,
        ))
    if padding is not None:
        # Numbers omits a side of zero, as `31-style-inset-2pt` stores 0pt.
        side = float(padding)
        properties.padding.SetInParent()
        if side:
            box = properties.padding
            box.left = box.top = box.right = box.bottom = side
    if cellStyle.verticalAlign is not None:
        properties.vertical_alignment = verticalAlignValues[cellStyle.verticalAlign]
    if cellStyle.textWrap is not None:
        properties.text_wrap = cellStyle.textWrap is CellStyleTextWrap.WRAP
    return properties


def composeCellStyleArchive(
    stylesheetId: int, properties: tstStyles.CellStylePropertiesArchive,
    parent: int | None = None,
) -> tst.CellStyleArchive:
    """Return a cell style holding these properties, a variation of `parent` if given.

    The one place a cell style is composed. Its `override_count` is how many
    properties it states, since Numbers ignores the properties of a style whose count
    says it states none, as findings-06 measured.
    """
    style = tst.CellStyleArchive(override_count=len(properties.ListFields()))
    if parent is not None:
        style.super.parent.identifier = parent
        style.super.is_variation = True
    style.super.stylesheet.identifier = stylesheetId
    style.cell_properties.CopyFrom(properties)
    return style


def readStylePool(
    index: ArchiveIndex, registry: PackageRegistry, store: tst.DataStore
) -> EntryPool[CellStyleKey]:
    """Return a table's `styleTable`, each cell style variation stored by its identity.

    A paragraph style is counted and never stored, so no cell style shares one.
    """
    dataList = index.resolve(store.styleTable, tst.TableDataList)
    cellStyleType = findArchiveTypeId(tst.CellStyleArchive)
    stored: dict[int, CellStyleKey] = {}
    for entry in dataList.entries:
        if index.typeOf(entry.reference) != cellStyleType:
            continue
        style = index.resolve(entry.reference, tst.CellStyleArchive)
        if style.super.is_variation:
            stored[int(entry.key)] = (
                int(style.super.parent.identifier),
                style.cell_properties.SerializeToString(deterministic=True),
            )

    def writeEntry(entry: tst.TableDataList.ListEntry, key: CellStyleKey) -> None:
        """Point an entry at a new variation holding the properties `key` serializes."""
        parent, serialized = key
        parentStyle = index.identifierResolve(parent, tst.CellStyleArchive)
        stylesheetId = int(parentStyle.super.stylesheet.identifier)
        properties = tstStyles.CellStylePropertiesArchive.FromString(serialized)
        identifier = registry.identifierAllocate()
        addStyles(
            index, registry, stylesheetId,
            [(identifier, composeCellStyleArchive(stylesheetId, properties, parent))],
            [(parent, identifier)],
        )
        entry.reference.identifier = identifier

    return EntryPool(dataList=dataList, noun="style", write=writeEntry, stored=stored)


def writeStylePool(
    index: ArchiveIndex, registry: PackageRegistry, store: tst.DataStore,
    pool: EntryPool[CellStyleKey],
) -> None:
    """Write a table's style list, declaring each style it names.

    Numbers loads no style its list leaves undeclared, so it drew none of the fills
    pybers wrote until the list declared them, as `99` showed.
    """
    identifier = store.styleTable.identifier
    declared = registry.referencesReconcile(identifier, pool.dataList)
    index.archiveWrite(identifier, pool.dataList, declared)


def applyCellStyle(
    index: ArchiveIndex, pool: EntryPool[CellStyleKey], raw: bytes,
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
    properties = composeCellProperties(asked or CellStyle(), carried)
    if not properties.ListFields():
        if previous is not None:
            pool.release(previous)
        return applySlotValue(raw, cellStyleSlot, None)
    key = pool.keyFor(
        (parent, properties.SerializeToString(deterministic=True)), previous
    )
    return applySlotValue(raw, cellStyleSlot, key)


# The key of a person's paragraph style, numbered apart from the theme's.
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
                raise WriteError(composeRefusal(
                    f"The {name} {target!r}", "specifies no style this document "
                    "holds", notDone=nothingWritten,
                ))
            text = f"{name} {{ identifier: {identifier} }}"
        text_format.Merge(text, archive)


@functools.cache
def readKnownTypefaces() -> Typefaces:
    """Return the typefaces pybers knows, read once, to resolve a bare font name."""
    from pybers.typeface.typefaces import openTypefaces

    return openTypefaces()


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
    """Return a named style whose bare font name gains both flags, counted.

    A flag the run inherits would overrule the font otherwise (findings-04-text.md),
    so the flags come from the typefaces pybers knows. A name nobody knows keeps the
    flags given, and Numbers asks the person to replace the font.
    """
    style = named.properties
    if style.font is None or (
        style.fontWeight is not None and style.fontSlant is not None
    ):
        return named
    known = readKnownTypefaces().font(postScriptName=style.font)
    if known is None:
        return named
    _, fontWeight, fontSlant = findFontFlags(known, style.fontWeight, style.fontSlant)
    resolved = replace(style, fontWeight=fontWeight, fontSlant=fontSlant)
    count = named._overrideCount + (
        countStatedProperties(resolved) - countStatedProperties(style)
    )
    if isinstance(named, ParagraphStyleNamed):
        assert isinstance(resolved, ParagraphStyle)
        return replace(named, properties=resolved, _overrideCount=count)
    assert isinstance(resolved, CharacterStyle)
    return replace(named, properties=resolved, _overrideCount=count)


def applyTextStyle(
    style: TextStyleBase, archive: tswp.CharacterStylePropertiesArchive,
    findIdentifier: StyleIdentifierFinder,
) -> None:
    """Write a style's character properties, its color in both fields Numbers uses."""
    applyArchiveFields(archive, style.archiveFields, findIdentifier)
    if style.font is not None:
        archive.font_name = style.font
    if style.fontWeight is not None:
        archive.bold = style.fontWeight is TypefaceWeight.BOLD
    if style.fontSlant is not None:
        archive.italic = style.fontSlant is not TypefaceSlant.NORMAL
    if style.fontSize is not None:
        archive.font_size = float(style.fontSize)
    if style.textColor is not None:
        archive.font_color.CopyFrom(composeColor(style.textColor))
        archive.tsd_fill.color.CopyFrom(composeColor(style.textColor))


def composeParagraphStyleArchive(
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
    if properties.lineHeight is not None:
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
    ):
        if length is not None:
            setattr(paragraph, field, float(length))


def composeCharacterStyleArchive(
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


def composeNumbersCharacterStyles(
    stylesheetId: int,
) -> tuple[tuple[str, tswp.CharacterStyleArchive], ...]:
    """Return the archives of `None` and `Link` by key, as every Numbers document has.

    They match 106b-created-character-style-added: `None` states nothing, and `Link`
    states only an underline.
    """
    none = composeCharacterStyleArchive("None", 0, stylesheetId, noneCharacterKey)
    link = composeCharacterStyleArchive("Link", 1, stylesheetId, linkCharacterKey)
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
        registry.archiveReplace(
            identifier, style, registry.referencesReconcile(identifier, style),
        )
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
    and name, which is how a created document's styles meet the package composed for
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

    def adopt[NamedT: (ParagraphStyleNamed, CharacterStyleNamed)](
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
        adopt(each, stored.paragraphStyles) for each in styles.paragraphStyles
    ]
    characters = [
        adopt(each, stored.characterStyles) for each in styles.characterStyles
    ]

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

    updated = updateNamedStyles(
        [*paragraphs, *characters], stored, index, registry, findIdentifier
    )
    if all(each._identifier is not None for each in paragraphs) and all(
        each._identifier is not None for each in characters
    ):
        # Nothing created, so the model stands unless an update or removal wrote.
        if removeNamedStyles(removals, index, registry, findIdentifier) or updated:
            return readDocumentStyles(index)
        return DocumentStyles(tuple(paragraphs), tuple(characters))

    themeId = int(root.theme.identifier)
    theme = index.resolve(root.theme, tn.ThemeArchive)
    presets = theme.super.Extensions[tswp.ThemePresetsArchive.extension]
    keys = {entry.identifier for entry in stylesheet.identifier_to_style_map}
    created: list[tuple[int, Message]] = []
    for position, named in enumerate(paragraphs):
        if named._identifier is not None:
            continue
        key = next(
            paragraphStyleKey.format(number) for number in range(len(keys) + 1)
            if paragraphStyleKey.format(number) not in keys
        )
        keys.add(key)
        identifier = registry.identifierAllocate()
        created.append((identifier, composeParagraphStyleArchive(
            named, stylesheetId, key, findIdentifier
        )))
        stylesheet.identifier_to_style_map.add(
            identifier=key, style=tsp.Reference(identifier=identifier)
        )
        presets.paragraph_style_presets.add(identifier=identifier)
        paragraphs[position] = replace(named, _identifier=identifier)
    newCharacters = [each for each in characters if each._identifier is None]
    if newCharacters:
        for key, style in composeNumbersCharacterStyles(stylesheetId):
            if key in keys:
                continue
            identifier = registry.identifierAllocate()
            created.append((identifier, style))
            stylesheet.identifier_to_style_map.add(
                identifier=key, style=tsp.Reference(identifier=identifier)
            )
        listed = list(presets.character_style_presets)
        for position, character in enumerate(characters):
            if character._identifier is not None:
                continue
            identifier = registry.identifierAllocate()
            character = resolveNamedFont(character)
            style = composeCharacterStyleArchive(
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
    themeReferences = registry.strongReferencesOf(themeId)
    themeReferences.extend(identifier for identifier, _ in created)
    registry.archiveReplace(themeId, theme, themeReferences)
    removeNamedStyles(removals, index, registry, findIdentifier)
    # Read back, so the model matches what reopening the document would read.
    return readDocumentStyles(index)


__all__ = [
    "composeStroke",
    "composeNumbersCharacterStyles",
    "writeNamedStyles",
    "CellStyleKey",
    "addStyles",
    "applyCellStyle",
    "composeCellProperties",
    "composeCellStyleArchive",
    "readStylePool",
    "writeStylePool",
]
