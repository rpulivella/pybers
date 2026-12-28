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
from pybers._generated import TSCHArchives_pb2 as tsch
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.index import ArchiveIndex
from pybers._persistence.metadata import PackageRegistry
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId
from pybers.addressing.reference import DrawableReference, SheetReference
from pybers.color.colors import (
    findNearestFloat32,
    findShortestDecimal,
    findStoredNumber,
)
from pybers.document.sheets import Document, Sheet
from pybers.drawable._create import (
    applyMaskFrame,
    applyRectanglePath,
    createGroups,
    createMask,
    createTextBoxes,
)
from pybers.drawable._read import (
    DrawableReading,
    flipFlag,
    heightStatedFlag,
    readCropWindow,
    readDrawableStyle,
    readImageCrop,
    readMediaLook,
    readShapeLook,
    readStoredGroup,
    widthStatedFlag,
)
from pybers.drawable._remove import (
    LookArchive,
    findStyleHeader,
    findStyleReference,
    listRemovedDrawables,
    removeArchives,
    removeUnusedVariation,
)
from pybers.drawable.drawables import (
    AUTO,
    Drawable,
    DrawableBase,
    DrawableGroup,
    DrawableImage,
    DrawableOther,
    DrawablePropertyStorage,
    DrawableShape,
    DrawableStyle,
    DrawableTextBox,
    DrawableType,
    iterateDrawables,
    listStoredProperties,
    offeredFields,
)
from pybers.drawable.geometry import (
    DrawableBounds,
    findImageFrame,
    findMembersBounds,
    moveInnerFrame,
    resolveGroupFrame,
    shiftFrame,
)
from pybers.drawable.update import findZIndex
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.richtext._write import StyleCache, applyStorageRuns, buildTextStorage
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

# The fields a drawable's own archive states, and those its style archive states.
drawableFields: tuple[str, ...] = listStoredProperties(DrawablePropertyStorage.DRAWABLE)
lookFields: tuple[str, ...] = listStoredProperties(DrawablePropertyStorage.STYLE)
# A table's size is its tracks', so its own archive states only where it sits.
tableFields: tuple[str, ...] = tuple(
    each for each in drawableFields
    if each in offeredFields[DrawableType.TABLE] and each not in ("width", "height")
)

# Each outline a shape can have whose size is its `naturalSize`.
outlineClasses = (
    tsd.BezierPathSourceArchive, tsd.EditableBezierPathSourceArchive,
    tsd.PointPathSourceArchive, tsd.ScalarPathSourceArchive,
)
# The width Numbers states on a drawable's hidden border, where a cell's is 0.
hiddenStrokeWidth: float = 1.0

# The fields of a storage that contains only text.
textFields: frozenset[str] = frozenset({
    "style_sheet", "text", "in_document", "table_para_style",
    "table_char_style", "table_para_data", "table_para_starts", "table_para_bidi",
    "table_list_style", "table_drop_cap_style", "table_language", "table_dictation",
})

def findDrawableArchive(
    index: ArchiveIndex, identifier: int
) -> tuple[Message, tsd.DrawableArchive] | None:
    """Return a drawable's own archive and the `TSD.DrawableArchive` inside it.

    Returns None for an unknown type, which pybers never edits.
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
    if typeId == findArchiveTypeId(tsch.ChartDrawableArchive):
        chart = index.identifierResolve(identifier, tsch.ChartDrawableArchive)
        return chart, chart.super
    if typeId == findArchiveTypeId(tst.TableInfoArchive):
        table = index.identifierResolve(identifier, tst.TableInfoArchive)
        return table, table.super
    return None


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


def applyPathSize(
    source: tsd.PathSourceArchive, size: tsp.Size, isTextBox: bool
) -> None:
    """Write a shape's size onto its outline, scaling each vertex and control point.

    Numbers scales a path by the same two factors as its size (`122c`).

    A text box's height is 0 until Numbers lays its text out, its path never scaled.
    """
    for _, outline in source.ListFields():
        if isinstance(outline, tsd.CalloutPathSourceArchive):
            natural = outline.natural_size
            if outline.center_tail:
                # A quote bubble's tail hangs below it, and its ends stay round.
                outline.tail_position.y += size.height - natural.height
                outline.corner_radius += (
                    min(size.width, size.height) - min(natural.width, natural.height)
                ) / 2
        elif isinstance(outline, outlineClasses):
            natural = outline.naturalSize
        else:
            continue
        if isinstance(outline, tsd.BezierPathSourceArchive) and not isTextBox:
            for element in outline.path.elements:
                for each in element.points:
                    each.x *= size.width / natural.width if natural.width else 1
                    each.y *= size.height / natural.height if natural.height else 1
        natural.width, natural.height = size.width, size.height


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
    if isinstance(root, tswp.ShapeInfoArchive) and any(
        each in stated and not isStoredEqual(getattr(stored, each), stated[each])
        for each in ("width", "height")
    ):
        applyPathSize(root.super.pathsource, drawable.geometry.size, root.is_text_box)
    index.archiveWrite(identifier, root)


def isFrameStored(stored: DrawableStyle | None, style: DrawableStyle) -> bool:
    """Report whether a member's place, size and rotation equal the stored ones."""
    return stored is not None and all(
        isStoredEqual(getattr(stored, each), getattr(style, each))
        for each in ("left", "top", "width", "height", "rotate")
    )


def writeImageFrame(
    index: ArchiveIndex, registry: PackageRegistry, identifier: int,
    style: DrawableStyle,
) -> None:
    """Write the whole image an image's style shows, and its crop as its mask's frame.

    Its original size follows its frame. A crop gains a mask where it has none, and
    uncropping resets the mask to cover the frame, as Numbers does (`35e` to `35g`).
    """
    image = index.identifierResolve(identifier, tsd.ImageArchive)
    read = readImageCrop(index, image, readDrawableStyle(image.super, 0))
    if all(
        getattr(read, each) == getattr(style, each)
        for each in (*drawableFields, "objectViewBox")
    ):
        return
    whole, crop = findImageFrame(style)
    held = readCropWindow(index, image)
    writeFrame(index, identifier, whole, drawableFields)
    size = image.super.geometry.size
    original = image.originalSize
    if (original.width, original.height) != (size.width, size.height):
        image.originalSize.width, image.originalSize.height = size.width, size.height
        index.archiveWrite(identifier, image)
    if crop is None and held is None:
        return
    shown = crop or DrawableBounds(
        Decimal(0), Decimal(0), findShortestDecimal(size.width),
        findShortestDecimal(size.height),
    )
    wanted = (
        findNearestFloat32(float(shown.left)), findNearestFloat32(float(shown.top)),
        findNearestFloat32(float(shown.width)), findNearestFloat32(float(shown.height)),
    )
    if not image.HasField("mask"):
        createMask(index, registry, identifier, wanted)
        return
    mask = index.resolve(image.mask, tsd.MaskArchive)
    geometry = mask.super.geometry
    if wanted == (
        geometry.position.x, geometry.position.y, geometry.size.width,
        geometry.size.height,
    ):
        return
    applyMaskFrame(mask, wanted)
    if crop is None:
        applyRectanglePath(
            mask.pathsource.bezier_path_source.path, size.width, size.height
        )
    index.archiveWrite(image.mask.identifier, mask)


def writeGroupFrame(
    reading: DrawableReading, registry: PackageRegistry, group: DrawableGroup,
    style: DrawableStyle,
) -> None:
    """Write a group's frame, and its members' where one of theirs changed.

    While the members keep their places, the stored frame moves as far as the fitted one
    does and keeps its size, as Numbers writes a move (`121w`).
    """
    assert group.identifier is not None
    archive = reading.index.identifierResolve(group.identifier, tsd.GroupArchive)
    stored = readStoredGroup(reading, archive, group.identifier)
    # The order is `writeOrder`'s, so an unchanged group differs from it in that alone.
    read = resolveGroupFrame(stored)
    if replace(read.drawableStyle, zIndex=style.zIndex) == style and (
        read.drawables == group.drawables
    ):
        return
    held = {
        each.identifier: each.drawableStyle
        for each in resolveGroupFrame(stored).drawables
    }
    x = y = Decimal(0)
    if all(
        isFrameStored(held.get(each.identifier), each.drawableStyle)
        for each in group.drawables
    ):
        box = findMembersBounds(stored.drawables)
        moved = style if box is None else moveInnerFrame(
            stored.drawableStyle, box, style
        )
        if box is not None and moved is not style:
            style, x, y = moved, box.left, box.top
    # An automatic size is the members' to decide, so the stored one stays.
    writeFrame(reading.index, group.identifier, replace(
        style, width=None if style.width is AUTO else style.width,
        height=None if style.height is AUTO else style.height,
    ), drawableFields)
    writeFrames(reading, registry, group.drawables, x, y)


def writeFrames(
    reading: DrawableReading, registry: PackageRegistry,
    drawables: Sequence[DrawableOther],
    x: Decimal = Decimal(0), y: Decimal = Decimal(0),
) -> None:
    """Write each changed frame, `x` and `y` the place its group's members start."""
    for each in drawables:
        if each.identifier is None:
            continue
        style = shiftFrame(each.drawableStyle, x, y)
        if isinstance(each, DrawableGroup):
            writeGroupFrame(reading, registry, each, style)
        elif isinstance(each, DrawableImage):
            writeImageFrame(reading.index, registry, each.identifier, style)
        else:
            writeFrame(reading.index, each.identifier, style, drawableFields)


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
    assert header is not None
    varied = styleClass()
    parent = styleId
    if header.is_variation:
        varied.ParseFromString(current.SerializeToString())
        cleared = findStyleHeader(varied)
        assert cleared is not None
        cleared.Clear()
        parent = int(header.parent.identifier)
    applyLook(varied, look)
    stylesheetId = int(header.stylesheet.identifier)
    stated = findStyleHeader(varied)
    assert stated is not None
    applyStyleHeader(stated, stylesheetId, parent)
    identifier = registry.identifierBuild()
    addStyles(
        index, registry, stylesheetId, [(identifier, varied)], [(parent, identifier)]
    )
    return identifier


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
    """Write a sheet's list and each group's where the model's members or order differ.

    Nothing stores a z-index, so the order of these lists is the order drawn
    (findings-07-drawables.md). A drawable joining a list takes it as its parent, and
    its frame in that list's coordinates.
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
            held.append((each.identifier, group, group.children, each.drawables))
    for identifier, body, references, drawables in held:
        wanted = [
            each._identifier if isinstance(each, Table) else each.identifier
            for each in sorted(drawables, key=findZIndex)
        ]
        stored = [int(each.identifier) for each in references]
        if wanted == stored or None in wanted:
            continue
        del references[:]
        references.extend(tsp.Reference(identifier=each) for each in wanted)
        registry.archiveReferencesSet(identifier, body)
        joined = [
            each for each in drawables
            if isinstance(each, DrawableBase) and each.identifier not in stored
        ]
        for each in joined:
            assert each.identifier is not None
            found = findDrawableArchive(index, each.identifier)
            if found is not None:
                root, drawable = found
                drawable.parent.identifier = identifier
                index.archiveWrite(each.identifier, root)
        writeFrames(DrawableReading(index, {}, {}), registry, joined)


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
    """Create each drawable the model gained, remove each it lost, write the rest."""
    removed = listRemovedDrawables(document, index)
    createGroups(document, index, registry)
    createTextBoxes(document, index, registry)
    validateDrawablesHeld(document, index)
    for sheet in document.sheets:
        writeOrder(index, registry, sheet)
    if removed:
        removeArchives(index, registry, removed)
    reading = DrawableReading(index, {}, {})
    cache: StyleCache = {}
    for sheet in document.sheets:
        for table in sheet.tables:
            if table._identifier is not None:
                writeFrame(index, table._identifier, table.drawableStyle, tableFields)
        writeFrames(reading, registry, sheet.drawables)
        for drawable, _ in iterateDrawables(sheet.drawables):
            if drawable.identifier is not None:
                writeLook(
                    index, registry, drawable.identifier, drawable.drawableStyle
                )
                if isinstance(drawable, DrawableTextBox | DrawableShape):
                    writeText(index, registry, reading, drawable, cache)


__all__ = ["writeDrawables"]
