# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""The reader of a sheet's drawables other than its tables, each with its style.

A drawable's place in the order is its place in the sheet's or the group's list, the
only record of z-order (findings-07-drawables.md), so a table the reader skips still
counts toward the place of every drawable after it.
"""

from collections.abc import Iterable, Sequence
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSCHArchives_pb2 as tsch
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.index import ArchiveIndex, findRoot
from pybers._persistence.metadata import PackageRegistry
from pybers._persistence.types import findArchiveTypeId
from pybers.color.colors import findShortestDecimal
from pybers.drawable.drawables import (
    AUTO,
    DrawableChart,
    DrawableGroup,
    DrawableImage,
    DrawableLine,
    DrawableOther,
    DrawableShape,
    DrawableShapeType,
    DrawableStyle,
    DrawableTextBox,
    DrawableUnknown,
    DrawableViewBox,
    applyBox,
    horizontalFlip,
    iterateDrawables,
    noFlip,
)
from pybers.drawable.geometry import (
    DrawableBounds,
    findImageScale,
    findStyleBounds,
    resolveGroupFrame,
    resolveInnerFrame,
)
from pybers.errors import (
    ReadError,
    WriteError,
    composeFault,
    composeRejection,
    nothingRead,
    nothingWritten,
)
from pybers.richtext._read import readRichText
from pybers.richtext.edits import buildPlainRichText
from pybers.richtext.tree import RichText
from pybers.style._read import (
    readAppliedParagraphStyle,
    readShapeBox,
    readStroke,
    readStyleChain,
)
from pybers.style.cells import CellStyle, CellStyleTextWrap
from pybers.style.merging import updateStyles
from pybers.style.typography import (
    INITIAL,
    CharacterStyleApplied,
    ParagraphStyleApplied,
)

if TYPE_CHECKING:
    from pybers.document.sheets import Sheet

# `geometry.flags` bits: a width stated, a height stated, a horizontal flip.
widthStatedFlag: int = 1
heightStatedFlag: int = 2
flipFlag: int = 4


def readDrawableStyle(
    drawable: tsd.DrawableArchive, zIndex: int, look: DrawableStyle | None = None
) -> DrawableStyle:
    """Return a drawable's frame, rotation, flip, locks and order over its `look`.

    `look` holds the opacity, box and border its style states. A text box sized
    to its text states no width or height in `geometry.flags`, and stores zero for
    each (findings-07-drawables.md).
    """
    geometry = drawable.geometry
    flags = geometry.flags
    return replace(
        look or DrawableStyle(),
        left=findShortestDecimal(geometry.position.x),
        top=findShortestDecimal(geometry.position.y),
        width=(
            findShortestDecimal(geometry.size.width) if flags & widthStatedFlag
            else AUTO
        ),
        height=(
            findShortestDecimal(geometry.size.height) if flags & heightStatedFlag
            else AUTO
        ),
        rotate=findShortestDecimal(geometry.angle),
        scale=horizontalFlip if flags & flipFlag else noFlip,
        zIndex=zIndex,
        lock=drawable.locked,
        aspectRatioLock=drawable.aspect_ratio_locked,
    )


type LookProperties = tsd.ShapeStylePropertiesArchive | tsd.MediaStylePropertiesArchive


def readLook(stated: Sequence[LookProperties]) -> DrawableStyle:
    """Return the opacity and border the nearest of a style chain's properties state."""
    opacity = next((each.opacity for each in stated if each.HasField("opacity")), None)
    stroke = next((each.stroke for each in stated if each.HasField("stroke")), None)
    return DrawableStyle(
        opacity=None if opacity is None else findShortestDecimal(opacity),
        border=None if stroke is None else readStroke(stroke),
    )


def readShapeChain(
    index: ArchiveIndex, reference: tsp.Reference
) -> list[tswp.ShapeStyleArchive]:
    """Return a shape's or a line's style and each it inherits from, nearest first."""
    return [
        archive for _, archive in readStyleChain(
            index, int(reference.identifier), tswp.ShapeStyleArchive
        )
    ]


def readShapeLook(
    index: ArchiveIndex, reference: tsp.Reference, textWrap: CellStyleTextWrap
) -> DrawableStyle:
    """Return a shape's opacity, box and border, each the nearest its styles state."""
    return readChainLook(readShapeChain(index, reference), textWrap)


def readChainLook(
    chain: Sequence[tswp.ShapeStyleArchive], textWrap: CellStyleTextWrap
) -> DrawableStyle:
    """Return the look a style and those it inherits from state, nearest first."""
    box = updateStyles(*(readShapeBox(each) for each in chain), CellStyle())
    return applyBox(
        readLook([each.super.shape_properties for each in chain]),
        replace(box, textWrap=textWrap),
    )


def findTextBoxPreset(index: ArchiveIndex) -> int:
    """Return the id of the style the theme gives a new text box."""
    theme = index.resolve(findRoot(index).theme, tn.ThemeArchive)
    presets = theme.super.Extensions[tsd.ThemePresetsArchive.extension]
    if not presets.textbox_style_presets:
        raise WriteError(composeRejection(
            "The document's theme",
            "offers no text box style",
            notDone=nothingWritten,
        ))
    return int(presets.textbox_style_presets[0].identifier)


def readTextBoxPreset(index: ArchiveIndex) -> DrawableTextBox:
    """Return the empty text box a theme offers, in the paragraph style it states.

    That style is `Default` by name where the preset states none.
    """
    reference = tsp.Reference(identifier=findTextBoxPreset(index))
    stated = next((
        int(each.shape_properties.paragraph_style.identifier)
        for each in readShapeChain(index, reference)
        if each.shape_properties.HasField("paragraph_style")
    ), None)
    return DrawableTextBox(
        readDrawableStyle(
            tsd.DrawableArchive(), 0,
            readShapeLook(index, reference, CellStyleTextWrap.NOWRAP),
        ),
        buildPlainRichText("", ParagraphStyleApplied("Default") if stated is None
                           else readAppliedParagraphStyle(index, stated, {})),
    )


def readMarker(end: tsd.LineEndArchive) -> str | None:
    """Return a line end by its name with hyphens, `simple-arrow`, or None for none.

    A plain line stores a line end whose name is empty.
    """
    return end.identifier.replace(" ", "-") if end.identifier else None


def readLineLook(index: ArchiveIndex, reference: tsp.Reference) -> DrawableStyle:
    """Return a line's opacity, border and markers, with no box, which a line lacks.

    Numbers draws the head line end at the path's end (findings-07-drawables.md).
    """
    stated = [each.super.shape_properties for each in readShapeChain(index, reference)]
    head = next(
        (each.head_line_end for each in stated if each.HasField("head_line_end")), None
    )
    tail = next(
        (each.tail_line_end for each in stated if each.HasField("tail_line_end")), None
    )
    return replace(
        readLook(stated),
        markerStart=None if tail is None else readMarker(tail),
        markerEnd=None if head is None else readMarker(head),
    )


def readMediaLook(index: ArchiveIndex, reference: tsp.Reference) -> DrawableStyle:
    """Return an image's opacity and border, each the nearest its styles state."""
    return readLook([
        archive.media_properties for _, archive in readStyleChain(
            index, int(reference.identifier), tsd.MediaStyleArchive
        )
    ])


class DrawableReading:
    """What reading one document's drawables shares: the text styles already read.

    Shared with the tables' reader, so a cell and a drawable reaching one style archive
    hold one object.
    """

    def __init__(
        self, index: ArchiveIndex,
        paragraphsRead: dict[int, ParagraphStyleApplied],
        charactersRead: dict[int, CharacterStyleApplied],
    ) -> None:
        self.index = index
        self.paragraphsRead, self.charactersRead = paragraphsRead, charactersRead
        self.fileNames: dict[int, str] | None = None

    def imageFileFind(self, image: tsd.ImageArchive) -> str | None:
        """Return an image's original file name, from its data record in the package."""
        if self.fileNames is None:
            self.fileNames = {
                each.identifier: each.preferred_file_name
                for each in PackageRegistry(self.index).metadata.datas
            }
        return self.fileNames.get(image.data.identifier) if image.HasField(
            "data"
        ) else None

    def richTextRead(self, info: tswp.ShapeInfoArchive) -> RichText:
        """Return a text box's or shape's text from its owned storage.

        `deprecated_storage` references the same archive, so only `owned_storage` is
        read (findings-07-drawables.md).
        """
        if not info.HasField("owned_storage"):
            raise ReadError(composeFault(
                "A text box or a shape", "holds no owned storage for its text",
                nothingRead,
            ))
        storage = self.index.resolve(info.owned_storage, tswp.StorageArchive)
        return readRichText(
            self.index, storage, self.paragraphsRead, self.charactersRead
        )


# Each parametric, point-defined and fixed library shape, by its stored path source
# (findings-07-drawables.md). A fixed path's corners are scaled to its own extent.
scalarShapes: dict[int, DrawableShapeType] = {
    0: DrawableShapeType.ROUNDED_RECTANGLE, 1: DrawableShapeType.POLYGON,
}
pointShapes: dict[int, DrawableShapeType] = {
    1: DrawableShapeType.ARROW, 10: DrawableShapeType.DOUBLE_ARROW,
    100: DrawableShapeType.STAR,
}
# A fixed path's corners, scaled to its own extent and compared at two decimals.
cornerShapes: dict[tuple[tuple[str, str], ...], DrawableShapeType] = {
    (("0", "0"), ("1", "0"), ("1", "1"), ("0", "1")): DrawableShapeType.RECTANGLE,
    (("0.5", "0"), ("1", "1"), ("0", "1")): DrawableShapeType.TRIANGLE,
    (("0", "0"), ("0", "1"), ("1", "1")): DrawableShapeType.RIGHT_TRIANGLE,
    (("0", "0.5"), ("0.5", "1"), ("1", "0.5"), ("0.5", "0")): DrawableShapeType.DIAMOND,
    (("0.21", "0"), ("0", "1"), ("0.79", "1"), ("1", "0")):
        DrawableShapeType.PARALLELOGRAM,
}
# A fixed path drawn with curves, by its elements' types alone.
elementShapes: dict[tuple[int, ...], DrawableShapeType] = {
    (tsp.Path.moveTo, *(tsp.Path.curveTo,) * 4, tsp.Path.closeSubpath, tsp.Path.moveTo):
        DrawableShapeType.OVAL,
    (tsp.Path.moveTo, tsp.Path.curveTo, tsp.Path.curveTo, tsp.Path.lineTo,
     tsp.Path.curveTo, tsp.Path.curveTo, tsp.Path.lineTo, tsp.Path.closeSubpath,
     tsp.Path.moveTo): DrawableShapeType.CAPSULE,
}
cornerPlaces: Decimal = Decimal("0.01")


def formatCornerPlace(value: float, low: float, extent: float) -> str:
    """Return a corner's place along one axis of its path, 0 to 1, at two decimals."""
    place = Decimal((value - low) / extent).quantize(cornerPlaces)
    return format(place.normalize(), "f")


def findCornerShape(path: tsp.Path) -> DrawableShapeType:
    """Return the fixed library shape a closed straight path's corners draw, or custom.

    A path returning to its start before it closes repeats that corner, so a corner
    equal to the first is dropped.
    """
    points = [
        each.points[0] for each in path.elements
        if each.type in (tsp.Path.moveTo, tsp.Path.lineTo) and each.points
    ]
    if not points:
        return DrawableShapeType.CUSTOM
    first = points[0]
    corners = [
        first, *(each for each in points[1:] if (each.x, each.y) != (first.x, first.y))
    ]
    xs, ys = [each.x for each in corners], [each.y for each in corners]
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    if not width or not height:
        return DrawableShapeType.CUSTOM
    scaled = tuple(
        (formatCornerPlace(each.x, min(xs), width),
         formatCornerPlace(each.y, min(ys), height))
        for each in corners
    )
    return cornerShapes.get(scaled, DrawableShapeType.CUSTOM)


def findShapeType(shape: tsd.ShapeArchive) -> DrawableShapeType:
    """Return the item of Numbers' shape library a shape's path source is."""
    source = shape.pathsource
    if source.HasField("scalar_path_source"):
        scalar = source.scalar_path_source.type
        return scalarShapes.get(scalar, DrawableShapeType.CUSTOM)
    if source.HasField("point_path_source"):
        return pointShapes.get(source.point_path_source.type, DrawableShapeType.CUSTOM)
    if source.HasField("callout_path_source"):
        return (
            DrawableShapeType.QUOTE_BUBBLE if source.callout_path_source.center_tail
            else DrawableShapeType.CALLOUT
        )
    if source.HasField("bezier_path_source"):
        path = source.bezier_path_source.path
        drawn = elementShapes.get(tuple(each.type for each in path.elements))
        return drawn if drawn is not None else findCornerShape(path)
    return DrawableShapeType.CUSTOM


def isPathOpen(shape: tsd.ShapeArchive) -> bool:
    """Report whether a shape's bezier path never closes, which makes it a line."""
    source = shape.pathsource
    return source.HasField("bezier_path_source") and not any(
        element.type == tsp.Path.closeSubpath
        for element in source.bezier_path_source.path.elements
    )


def readDrawable(
    reading: DrawableReading, reference: tsp.Reference, zIndex: int
) -> DrawableOther | None:
    """Return the drawable a reference resolves to, or None for a table.

    An archive type pybers does not read is a `DrawableUnknown`, which keeps its
    place in the order and is otherwise carried through as stored.
    """
    index = reading.index
    typeId = index.referenceTypeFind(reference)
    identifier = int(reference.identifier)
    if typeId == findArchiveTypeId(tst.TableInfoArchive):
        return None
    if typeId == findArchiveTypeId(tswp.ShapeInfoArchive):
        info = index.resolve(reference, tswp.ShapeInfoArchive)
        drawable = info.super.super
        if info.is_text_box:
            sized = drawable.geometry.flags & widthStatedFlag
            wrap = CellStyleTextWrap.WRAP if sized else CellStyleTextWrap.NOWRAP
            look = readShapeLook(index, info.super.style, wrap)
            return DrawableTextBox(
                readDrawableStyle(drawable, zIndex, look), reading.richTextRead(info),
                identifier=identifier,
            )
        if isPathOpen(info.super):
            look = readLineLook(index, info.super.style)
            return DrawableLine(
                readDrawableStyle(drawable, zIndex, look), identifier=identifier
            )
        look = readShapeLook(index, info.super.style, CellStyleTextWrap.WRAP)
        return DrawableShape(
            readDrawableStyle(drawable, zIndex, look), reading.richTextRead(info),
            findShapeType(info.super), identifier=identifier,
        )
    if typeId == findArchiveTypeId(tsd.ConnectionLineArchive):
        line = index.resolve(reference, tsd.ConnectionLineArchive)
        look = readLineLook(index, line.super.style)
        return DrawableLine(
            readDrawableStyle(line.super.super, zIndex, look), identifier=identifier
        )
    if typeId == findArchiveTypeId(tsd.ImageArchive):
        image = index.resolve(reference, tsd.ImageArchive)
        stored = readDrawableStyle(
            image.super, zIndex, readMediaLook(index, image.style)
        )
        return DrawableImage(
            readImageCrop(index, image, stored), reading.imageFileFind(image),
            image.super.accessibility_description or None, identifier=identifier,
        )
    if typeId == findArchiveTypeId(tsch.ChartDrawableArchive):
        chart = index.resolve(reference, tsch.ChartDrawableArchive)
        return DrawableChart(
            readDrawableStyle(chart.super, zIndex), identifier=identifier
        )
    if typeId == findArchiveTypeId(tsd.GroupArchive):
        group = index.resolve(reference, tsd.GroupArchive)
        return resolveGroupFrame(readStoredGroup(reading, group, identifier, zIndex))
    return DrawableUnknown(
        DrawableStyle(zIndex=zIndex), archiveType=typeId, identifier=identifier
    )


def readImageCrop(
    index: ArchiveIndex, image: tsd.ImageArchive, stored: DrawableStyle
) -> DrawableStyle:
    """Return an image's style as its crop shows it, beside its crop and natural size.

    The crop is in the image's own points, its mask's frame over the image's scale.
    """
    width = findShortestDecimal(image.naturalSize.width)
    height = findShortestDecimal(image.naturalSize.height)
    natural = replace(
        stored, objectViewBox=INITIAL, naturalWidth=width, naturalHeight=height
    )
    window = readCropWindow(index, image)
    shown = natural if window is None else resolveInnerFrame(natural, window)
    if shown is natural:
        return natural
    assert window is not None
    x, y = findImageScale(natural)
    return replace(shown, objectViewBox=DrawableViewBox(
        window.left / x, window.top / y, window.width / x, window.height / y
    ))


def readCropWindow(
    index: ArchiveIndex, image: tsd.ImageArchive
) -> DrawableBounds | None:
    """Return the part of an image its crop shows, from the image's own top left."""
    if not image.HasField("mask"):
        return None
    mask = index.resolve(image.mask, tsd.MaskArchive)
    return findStyleBounds(readDrawableStyle(mask.super, 0))


def readStoredGroup(
    reading: DrawableReading, group: tsd.GroupArchive, identifier: int, zIndex: int = 0
) -> DrawableGroup:
    """Return a group as stored, its frame and its members' not yet fitted."""
    return DrawableGroup(
        readDrawableStyle(group.super, zIndex),
        readDrawables(reading, group.children),
        identifier=identifier,
    )


def readDrawables(
    reading: DrawableReading, references: Iterable[tsp.Reference]
) -> tuple[DrawableOther, ...]:
    """Return the drawables a sheet's or a group's list holds, tables skipped.

    Each one's `zIndex` is its place in that list counted from one, tables counted.
    """
    found: list[DrawableOther] = []
    for zIndex, reference in enumerate(references, start=1):
        drawable = readDrawable(reading, reference, zIndex)
        if drawable is not None:
            found.append(drawable)
    return tuple(found)


def readStoredDrawables(
    reading: DrawableReading, sheet: Sheet
) -> list[DrawableOther]:
    """Return every drawable a sheet's file holds, at any depth, none if it is new."""
    if sheet._identifier is None or sheet._identifier not in reading.index.byIdentifier:
        return []
    archive = reading.index.identifierResolve(sheet._identifier, tn.SheetArchive)
    return [
        each for each, _ in iterateDrawables(
            readDrawables(reading, archive.drawable_infos)
        )
    ]


__all__ = [
    "DrawableReading", "findTextBoxPreset", "isPathOpen", "readChainLook",
    "readCropWindow", "readTextBoxPreset", "readDrawable", "readDrawableStyle",
    "readDrawables", "readStoredDrawables", "readStoredGroup",
]
