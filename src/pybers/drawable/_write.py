# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Each drawable's frame, flip and locks, written to its archive where the model differs.

The save compares a drawable's style against its stored archive and writes only a
difference, so an unchanged drawable keeps its archive byte for byte. A table's
size is the sum of its lines, so only its place and lock reach its archive here.

Private. The archive half of the drawable feature.
"""

from collections.abc import Iterator, Sequence
from dataclasses import replace
from decimal import Decimal

from google.protobuf.message import Message

from pybers._generated import TSDArchives_pb2 as tsd
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.index import ArchiveIndex
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId
from pybers.addressing.reference import DrawableReference, SheetReference
from pybers.color.colors import findNearestFloat32, findShortestDecimal
from pybers.document.sheets import Document
from pybers.drawable._read import (
    flipFlag,
    heightStatedFlag,
    readDrawableStyle,
    widthStatedFlag,
)
from pybers.drawable.drawables import (
    DrawableGroup,
    DrawableOther,
    DrawableStyle,
)
from pybers.errors import WriteError, composeRejection, nothingWritten

# The fields this module writes for a drawable, and for a table.
frameFields: tuple[str, ...] = (
    "left", "top", "width", "height", "rotate", "scale", "lock", "aspectRatioLock",
)
tableFields: tuple[str, ...] = ("left", "top", "lock")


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
    """Report whether a value equals the stored one, comparing numbers as float32."""
    if isinstance(stored, Decimal) and isinstance(value, Decimal):
        return stored == findStoredNumber(value)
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
    if style.scale is not None and style.scale[0] == -1:
        flags |= flipFlag
    setChanged(geometry, "flags", flags)
    if style.rotate is not None:
        setChanged(geometry, "angle", float(style.rotate))
    setChanged(drawable, "locked", bool(style.lock))
    setChanged(drawable, "aspect_ratio_locked", bool(style.aspectRatioLock))


def listDrawables(drawables: Sequence[DrawableOther]) -> Iterator[DrawableOther]:
    """Yield each drawable at any depth, each group before its members."""
    for each in drawables:
        yield each
        if isinstance(each, DrawableGroup):
            yield from listDrawables(each.members)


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
    index.archiveWrite(identifier, root)


def validateDrawablesHeld(document: Document, index: ArchiveIndex) -> None:
    """Reject a drawable missing from the package, such as one a JSON form rebuilt.

    pybers creates no drawable but a table yet, so saving one would drop it.
    """
    for sheet in document.sheets:
        for drawable in listDrawables(sheet.drawables):
            if drawable.identifier not in index.byIdentifier:
                reference = (
                    str(DrawableReference(sheet.name, drawable.identifier))
                    if drawable.identifier is not None
                    else str(SheetReference(sheet.name))
                )
                raise WriteError(composeRejection(
                    f"`{reference}`", "is not in this document's file, and pybers "
                    "creates no drawable but a table yet",
                    "Save the document it was read from instead", nothingWritten,
                ))


def writeDrawableFrames(document: Document, index: ArchiveIndex) -> None:
    """Write every drawable's and table's frame and locks the model changed."""
    validateDrawablesHeld(document, index)
    for sheet in document.sheets:
        for table in sheet.tables:
            if table._identifier is not None:
                writeFrame(index, table._identifier, table.drawableStyle, tableFields)
        for drawable in listDrawables(sheet.drawables):
            if drawable.identifier is not None:
                writeFrame(
                    index, drawable.identifier, drawable.drawableStyle, frameFields
                )


__all__ = ["writeDrawableFrames"]
