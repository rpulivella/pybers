# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""The reader of a sheet's drawables other than its tables, each with its style.

A drawable's place in the order is its place in the sheet's or the group's list, the
only record of z-order (findings-07-drawables.md), so a table the reader skips still
counts toward the place of every drawable after it.
"""

from collections.abc import Iterable
from decimal import Decimal

from pybers._generated import TSCHArchives_pb2 as tsch
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.index import ArchiveIndex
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
    DrawableStyle,
    DrawableTextBox,
    DrawableUnknown,
)

# `geometry.flags` bits: a width stated, a height stated, a horizontal flip.
widthStatedFlag: int = 1
heightStatedFlag: int = 2
flipFlag: int = 4
noFlip: tuple[Decimal, Decimal] = (Decimal(1), Decimal(1))
horizontalFlip: tuple[Decimal, Decimal] = (Decimal(-1), Decimal(1))


def readDrawableStyle(drawable: tsd.DrawableArchive, zIndex: int) -> DrawableStyle:
    """Return a drawable's frame, rotation, flip, locks and place in its order.

    A text box sized to its text states no width or height in `geometry.flags`, and
    stores zero for each (findings-07-drawables.md).
    """
    geometry = drawable.geometry
    flags = geometry.flags
    return DrawableStyle(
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


def isPathOpen(shape: tsd.ShapeArchive) -> bool:
    """Report whether a shape's bezier path never closes, which makes it a line."""
    source = shape.pathsource
    return source.HasField("bezier_path_source") and not any(
        element.type == tsp.Path.closeSubpath
        for element in source.bezier_path_source.path.elements
    )


def readDrawable(
    index: ArchiveIndex, reference: tsp.Reference, zIndex: int
) -> DrawableOther | None:
    """Return the drawable a reference resolves to, or None for a table.

    An archive type pybers does not read is a `DrawableUnknown`, which keeps its
    place in the order and is otherwise carried through as stored.
    """
    typeId = index.referenceTypeFind(reference)
    identifier = int(reference.identifier)
    if typeId == findArchiveTypeId(tst.TableInfoArchive):
        return None
    if typeId == findArchiveTypeId(tswp.ShapeInfoArchive):
        info = index.resolve(reference, tswp.ShapeInfoArchive)
        style = readDrawableStyle(info.super.super, zIndex)
        if info.is_text_box:
            return DrawableTextBox(style, _identifier=identifier)
        if isPathOpen(info.super):
            return DrawableLine(style, _identifier=identifier)
        return DrawableShape(style, _identifier=identifier)
    if typeId == findArchiveTypeId(tsd.ConnectionLineArchive):
        line = index.resolve(reference, tsd.ConnectionLineArchive)
        return DrawableLine(
            readDrawableStyle(line.super.super, zIndex), _identifier=identifier
        )
    if typeId == findArchiveTypeId(tsd.ImageArchive):
        image = index.resolve(reference, tsd.ImageArchive)
        return DrawableImage(
            readDrawableStyle(image.super, zIndex), _identifier=identifier
        )
    if typeId == findArchiveTypeId(tsch.ChartDrawableArchive):
        chart = index.resolve(reference, tsch.ChartDrawableArchive)
        return DrawableChart(
            readDrawableStyle(chart.super, zIndex), _identifier=identifier
        )
    if typeId == findArchiveTypeId(tsd.GroupArchive):
        group = index.resolve(reference, tsd.GroupArchive)
        return DrawableGroup(
            readDrawableStyle(group.super, zIndex),
            readDrawables(index, group.children),
            _identifier=identifier,
        )
    return DrawableUnknown(
        DrawableStyle(zIndex=zIndex), archiveType=typeId, _identifier=identifier
    )


def readDrawables(
    index: ArchiveIndex, references: Iterable[tsp.Reference]
) -> tuple[DrawableOther, ...]:
    """Return the drawables a sheet's or a group's list holds, tables skipped.

    Each one's `zIndex` is its place in that list counted from one, tables counted.
    """
    found: list[DrawableOther] = []
    for zIndex, reference in enumerate(references, start=1):
        drawable = readDrawable(index, reference, zIndex)
        if drawable is not None:
            found.append(drawable)
    return tuple(found)


__all__ = ["isPathOpen", "readDrawable", "readDrawableStyle", "readDrawables"]
