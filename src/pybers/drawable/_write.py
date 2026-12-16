# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Each drawable's style, written to its archives where the model differs.

The save compares a drawable's style against its stored archive and writes only a
difference, so an unchanged drawable keeps its archive byte for byte. A table's
size is the sum of its lines, so only its place and lock reach its archive here.

Drawables share style archives, so an opacity, a box or a border is never written into
one. It becomes a new variation of the shared style, as Numbers writes it
(findings-07-drawables.md).

Private. The archive half of the drawable feature.
"""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Any

from google.protobuf.message import Message

from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSSArchives_pb2 as tss
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.index import ArchiveIndex
from pybers._persistence.metadata import PackageRegistry
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId
from pybers.addressing.reference import DrawableReference, SheetReference
from pybers.color.colors import findNearestFloat32, findShortestDecimal
from pybers.document.sheets import Document, Sheet
from pybers.drawable._create import createTextBoxes
from pybers.drawable._read import (
    DrawableReading,
    flipFlag,
    heightStatedFlag,
    readDrawableStyle,
    readMediaLook,
    readShapeLook,
    widthStatedFlag,
)
from pybers.drawable.drawables import (
    Drawable,
    DrawableGroup,
    DrawableShape,
    DrawableStyle,
    DrawableTextBox,
    iterateDrawables,
)
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.richtext._write import StyleCache, applyStorageRuns, buildTextStorage
from pybers.style._dependents import findHolders
from pybers.style._remove import removeStyle
from pybers.style._write import (
    addStyles,
    applyFill,
    applyPadding,
    applyStyleHeader,
    buildStroke,
    verticalAlignValues,
)
from pybers.style.cells import CellStyleTextWrap
from pybers.style.strokes import Stroke, StrokeEmpty, formatStroke
from pybers.table.cells import Table

# The fields this module writes for a drawable, and for a table.
drawableFields: tuple[str, ...] = (
    "left", "top", "width", "height", "rotate", "scale", "lock", "aspectRatioLock",
)
tableFields: tuple[str, ...] = ("left", "top", "lock")
# The fields a drawable's style archive states rather than its own.
lookFields: tuple[str, ...] = (
    "opacity", "background", "padding", "verticalAlign", "border",
)

# The width Numbers states on a drawable's hidden border, where a cell's is 0.
hiddenStrokeWidth: float = 1.0

# The fields of a storage that contains only text.
textFields: frozenset[str] = frozenset({
    "style_sheet", "text", "in_document", "table_para_style",
    "table_char_style", "table_para_data", "table_para_starts", "table_para_bidi",
    "table_list_style", "table_drop_cap_style", "table_language", "table_dictation",
})

type LookArchive = tswp.ShapeStyleArchive | tsd.MediaStyleArchive


def findDrawableArchive(
    index: ArchiveIndex, identifier: int
) -> tuple[Message, tsd.DrawableArchive] | None:
    """Return a drawable's own archive and the `TSD.DrawableArchive` inside it.

    Returns None for a chart or an unknown type, which pybers never edits.
    """
    typeId = readArchiveTypeId(index.archive(identifier))
    if typeId == findArchiveTypeId(tswp.ShapeInfoArchive):
        info = index.identifierResolve(identifier, tswp.ShapeInfoArchive)
        return info, info.super.super
    if typeId == findArchiveTypeId(tsd.ConnectionLineArchive):
        line = index.identifierResolve(identifier, tsd.ConnectionLineArchive)
        return line, line.super.super
    if typeId == findArchiveTypeId(tsd.ImageArchive):
        image = index.identifierResolve(identifier, tsd.ImageArchive)
        return image, image.super
    if typeId == findArchiveTypeId(tsd.GroupArchive):
        group = index.identifierResolve(identifier, tsd.GroupArchive)
        return group, group.super
    if typeId == findArchiveTypeId(tst.TableInfoArchive):
        table = index.identifierResolve(identifier, tst.TableInfoArchive)
        return table, table.super
    return None


def findStoredNumber(value: Decimal) -> Decimal:
    """Return a number as it reads back once Numbers stores it as a float32."""
    return findShortestDecimal(findNearestFloat32(float(value)))


def isStoredEqual(stored: object, value: object) -> bool:
    """Report whether a value equals the stored one, comparing numbers as float32.

    Two borders are equal when they print alike, since a hidden one's width varies.
    """
    if isinstance(stored, Decimal) and isinstance(value, Decimal):
        return stored == findStoredNumber(value)
    if isinstance(stored, Stroke) and isinstance(value, Stroke):
        return formatStroke(stored) == formatStroke(value)
    return stored == value


def setChanged(message: Message, name: str, value: object) -> None:
    """Set a field only when its value differs.

    Setting a protobuf field marks it present even when the value is the same, and the
    save then writes bytes the archive never held.
    """
    if getattr(message, name) != value:
        setattr(message, name, value)


def applyFrame(drawable: tsd.DrawableArchive, style: DrawableStyle) -> None:
    """Write a style's frame, rotation, flip and locks onto a drawable's archive."""
    geometry = drawable.geometry
    flags = geometry.flags & ~(widthStatedFlag | heightStatedFlag | flipFlag)
    if style.left is not None and style.top is not None:
        setChanged(geometry.position, "x", float(style.left))
        setChanged(geometry.position, "y", float(style.top))
    for name, flag in (("width", widthStatedFlag), ("height", heightStatedFlag)):
        length = getattr(style, name)
        if isinstance(length, Decimal):
            setChanged(geometry.size, name, float(length))
            flags |= flag
        elif geometry.flags & flag:
            setChanged(geometry.size, name, 0)
    if style.scale is not None and style.scale[0] == -1:
        flags |= flipFlag
    setChanged(geometry, "flags", flags)
    if style.rotate is not None:
        setChanged(geometry, "angle", float(style.rotate))
    setChanged(drawable, "locked", bool(style.lock))
    setChanged(drawable, "aspect_ratio_locked", bool(style.aspectRatioLock))


def writeFrame(
    index: ArchiveIndex, identifier: int, style: DrawableStyle, fields: Sequence[str]
) -> None:
    """Write one drawable's frame and locks where they differ from its archive's."""
    found = findDrawableArchive(index, identifier)
    if found is None:
        return
    root, drawable = found
    stored = readDrawableStyle(drawable, 0)
    stated = {
        each: getattr(style, each) for each in fields
        if getattr(style, each) is not None
    }
    if all(
        isStoredEqual(getattr(stored, each), value) for each, value in stated.items()
    ):
        return
    applyFrame(drawable, replace(stored, **stated))
    if isinstance(root, tswp.ShapeInfoArchive) and root.is_text_box:
        # Numbers stores a text box's width here too, 0 until it lays the text out.
        size = root.super.pathsource.bezier_path_source.naturalSize
        if not isStoredEqual(stored.width, style.width):
            size.width, size.height = drawable.geometry.size.width, 0
    index.archiveWrite(identifier, root)


def findStyleReference(root: Message) -> tsp.Reference | None:
    """Return a drawable's reference to its style, None for a group, which has none."""
    reference: tsp.Reference | None = None
    if isinstance(root, tswp.ShapeInfoArchive | tsd.ConnectionLineArchive):
        reference = root.super.style
    elif isinstance(root, tsd.ImageArchive):
        reference = root.style
    return reference


def readStoredLook(index: ArchiveIndex, root: Message) -> DrawableStyle:
    """Return the opacity, box and border a drawable's style archives state."""
    if isinstance(root, tsd.ImageArchive):
        return readMediaLook(index, root.style)
    assert isinstance(root, tswp.ShapeInfoArchive | tsd.ConnectionLineArchive)
    return readShapeLook(index, root.super.style, CellStyleTextWrap.WRAP)


def applyLook(archive: LookArchive, look: DrawableStyle) -> None:
    """Write each opacity, border and box property of `look` over a variation's own."""
    drawn = (
        archive.media_properties if isinstance(archive, tsd.MediaStyleArchive)
        else archive.super.shape_properties
    )
    if look.opacity is not None:
        drawn.opacity = float(look.opacity)
    if look.border is not None:
        drawn.stroke.CopyFrom(buildStroke(look.border))
        if isinstance(look.border.pattern, StrokeEmpty):
            drawn.stroke.width = hiddenStrokeWidth
    if isinstance(archive, tsd.MediaStyleArchive):
        archive.override_count = len(archive.media_properties.ListFields())
        return
    drawn, text = archive.super.shape_properties, archive.shape_properties
    if look.background is not None:
        applyFill(drawn.fill, look.background)
    if look.padding is not None:
        applyPadding(text.padding, look.padding)
    if look.verticalAlign is not None:
        aligned: Any = verticalAlignValues[look.verticalAlign]
        text.vertical_alignment = aligned
    # Numbers states one total in both counts, as each measured shape style does.
    stated = len(drawn.ListFields()) + len(text.ListFields())
    archive.override_count = archive.super.override_count = stated


def findStyleHeader(archive: LookArchive) -> tss.StyleArchive:
    """Return the part of a shape's or an image's style that states its parent."""
    header: tss.StyleArchive = (
        archive.super if isinstance(archive, tsd.MediaStyleArchive)
        else archive.super.super
    )
    return header


def createLookVariation(
    index: ArchiveIndex, registry: PackageRegistry, styleId: int,
    styleClass: type[LookArchive], look: DrawableStyle,
) -> int:
    """Return the id of a new variation stating `look` over what a style overrides.

    A variation's parent is always a root, so varying a variation copies its
    overrides and keeps its parent.
    """
    current = index.identifierResolve(styleId, styleClass)
    header = findStyleHeader(current)
    varied = styleClass()
    parent = styleId
    if header.is_variation:
        varied.ParseFromString(current.SerializeToString())
        findStyleHeader(varied).Clear()
        parent = int(header.parent.identifier)
    applyLook(varied, look)
    stylesheetId = int(header.stylesheet.identifier)
    applyStyleHeader(findStyleHeader(varied), stylesheetId, parent)
    identifier = registry.identifierBuild()
    addStyles(
        index, registry, stylesheetId, [(identifier, varied)], [(parent, identifier)]
    )
    return identifier


def removeUnusedVariation(
    index: ArchiveIndex, registry: PackageRegistry, styleId: int
) -> None:
    """Remove a variation its drawable no longer uses, as Numbers does (`34b`).

    A root, and a variation another archive still uses, both stay.
    """
    style = index.identifierResolve(styleId, Message)
    assert isinstance(style, tswp.ShapeStyleArchive | tsd.MediaStyleArchive)
    header = findStyleHeader(style)
    if not header.is_variation:
        return
    holders, unreadable = findHolders(index, styleId)
    if not unreadable and set(holders) <= {int(header.stylesheet.identifier)}:
        removeStyle(index, registry, styleId, None)


def writeLook(
    index: ArchiveIndex, registry: PackageRegistry, identifier: int,
    style: DrawableStyle,
) -> None:
    """Give a drawable a new style variation where its look changed."""
    found = findDrawableArchive(index, identifier)
    reference = None if found is None else findStyleReference(found[0])
    if found is None or reference is None:
        return
    root = found[0]
    stored = readStoredLook(index, root)
    changed: dict[str, Any] = {
        each: getattr(style, each) for each in lookFields
        if getattr(style, each) is not None
        and not isStoredEqual(getattr(stored, each), getattr(style, each))
    }
    if not changed:
        return
    before = int(reference.identifier)
    after = createLookVariation(
        index, registry, before,
        tsd.MediaStyleArchive if isinstance(root, tsd.ImageArchive)
        else tswp.ShapeStyleArchive,
        DrawableStyle(**changed),
    )
    declared = registry.strongReferencesRead(identifier)
    reference.identifier = after
    registry.archiveSet(
        identifier, root, [after if each == before else each for each in declared]
    )
    removeUnusedVariation(index, registry, before)


def writeText(
    index: ArchiveIndex, registry: PackageRegistry, reading: DrawableReading,
    drawable: DrawableTextBox | DrawableShape, cache: StyleCache,
) -> None:
    """Write a drawable's text if it changed.

    New text replaces the whole storage, since its tables count characters.
    """
    assert drawable.identifier is not None
    info = index.identifierResolve(drawable.identifier, tswp.ShapeInfoArchive)
    stored, wanted = reading.richTextRead(info), drawable.richText
    if stored == wanted:
        return
    identifier = int(info.owned_storage.identifier)
    if stored.text == wanted.text:
        applyStorageRuns(index, registry, identifier, wanted, cache)
        return
    storage = index.identifierResolve(identifier, tswp.StorageArchive)
    if any(field.name not in textFields for field, _ in storage.ListFields()):
        raise WriteError(composeRejection(
            f"The text of drawable {drawable.identifier}", "contains an object. "
            "Replacing it is not supported", notDone=nothingWritten,
        ))
    storage.CopyFrom(buildTextStorage(index, registry, None, wanted, cache))
    registry.archiveReferencesSet(identifier, storage)


def writeOrder(
    index: ArchiveIndex, registry: PackageRegistry, sheet: Sheet
) -> None:
    """Reorder a sheet's list and each group's where the model's order differs.

    Nothing stores a z-index, so the order of these lists is the order drawn
    (findings-07-drawables.md).
    """
    assert sheet._identifier is not None
    archive = index.identifierResolve(sheet._identifier, tn.SheetArchive)
    held: list[tuple[int, Message, Any, Sequence[Drawable]]] = [(
        sheet._identifier, archive, archive.drawable_infos,
        [*sheet.tables, *sheet.drawables],
    )]
    for each, _ in iterateDrawables(sheet.drawables):
        if isinstance(each, DrawableGroup) and each.identifier is not None:
            group = index.identifierResolve(each.identifier, tsd.GroupArchive)
            held.append((each.identifier, group, group.children, each.members))
    for identifier, body, references, drawables in held:
        places = {
            each._identifier if isinstance(each, Table) else each.identifier:
                each.drawableStyle.zIndex
            for each in drawables
        }
        stored = [int(each.identifier) for each in references]
        # A list holding a drawable the model cannot place is left as it is.
        if any(places.get(each) is None for each in stored):
            continue
        ordered = sorted(stored, key=lambda each: places[each] or 0)
        if ordered != stored:
            del references[:]
            references.extend(tsp.Reference(identifier=each) for each in ordered)
            registry.archiveSet(identifier, body)


def validateDrawablesHeld(document: Document, index: ArchiveIndex) -> None:
    """Reject a drawable missing from the package, such as one a JSON form rebuilt.

    pybers creates only a table and a text box, so saving any other would drop it.
    """
    for sheet in document.sheets:
        for drawable, _ in iterateDrawables(sheet.drawables):
            if drawable.identifier not in index.byIdentifier:
                reference = (
                    str(DrawableReference(sheet.name, drawable.identifier))
                    if drawable.identifier is not None
                    else str(SheetReference(sheet.name))
                )
                raise WriteError(composeRejection(
                    f"`{reference}`", "is not in this document's file. Creating "
                    "drawables other than tables and text boxes is not supported",
                    "Save the document it was read from instead", nothingWritten,
                ))


def writeDrawables(
    document: Document, index: ArchiveIndex, registry: PackageRegistry
) -> None:
    """Create each text box gained, then write each style the model changed."""
    createTextBoxes(document, index, registry)
    reading = DrawableReading(index, {}, {})
    cache: StyleCache = {}
    validateDrawablesHeld(document, index)
    for sheet in document.sheets:
        for table in sheet.tables:
            if table._identifier is not None:
                writeFrame(index, table._identifier, table.drawableStyle, tableFields)
        for drawable, _ in iterateDrawables(sheet.drawables):
            if drawable.identifier is not None:
                writeFrame(
                    index, drawable.identifier, drawable.drawableStyle, drawableFields
                )
                writeLook(
                    index, registry, drawable.identifier, drawable.drawableStyle
                )
                if isinstance(drawable, DrawableTextBox | DrawableShape):
                    writeText(index, registry, reading, drawable, cache)
        writeOrder(index, registry, sheet)


__all__ = ["writeDrawables"]
