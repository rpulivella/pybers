# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Remove the archives of each drawable the model no longer holds, as Numbers does.

A drawable takes its captions, its text, its mask, its members and each style variation
nothing else uses with it. A line connected to it stays and loses that connection
(findings-07-drawables.md).

Private. The archive half of the drawable feature.
"""

from google.protobuf.message import Message

from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSSArchives_pb2 as tss
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.index import ArchiveIndex
from pybers._persistence.metadata import PackageRegistry, listMessageReferences
from pybers._persistence.types import (
    archiveTypes,
    readArchiveTypeId,
)
from pybers.document.sheets import Document
from pybers.drawable._read import DrawableReading, readStoredDrawables
from pybers.drawable.drawables import iterateDrawables
from pybers.style._dependents import findHolders, readReferenceMap
from pybers.style._remove import removeStyle

type LookArchive = tswp.ShapeStyleArchive | tsd.MediaStyleArchive
type TextStyleArchive = tswp.ParagraphStyleArchive | tswp.CharacterStyleArchive


# Each style a drawable or its text can vary, whose variation goes with its last user.
styleClasses = (
    tswp.ShapeStyleArchive, tsd.MediaStyleArchive, tswp.ParagraphStyleArchive,
    tswp.CharacterStyleArchive,
)


def findStyleReference(root: Message) -> tsp.Reference | None:
    """Return a drawable's reference to its style, None for a group, which has none."""
    reference: tsp.Reference | None = None
    if isinstance(root, tswp.ShapeInfoArchive | tsd.ConnectionLineArchive):
        reference = root.super.style
    elif isinstance(root, tsd.ImageArchive):
        reference = root.style
    return reference


def findStyleHeader(archive: LookArchive | TextStyleArchive) -> tss.StyleArchive:
    """Return the part of a drawable's or its text's style that states its parent."""
    header: tss.StyleArchive = (
        archive.super.super if isinstance(archive, tswp.ShapeStyleArchive)
        else archive.super
    )
    return header


def removeUnusedVariation(
    index: ArchiveIndex, registry: PackageRegistry, styleId: int
) -> None:
    """Remove a variation nothing uses any more, as Numbers does (`34b`, `70c`).

    A root, and a variation another archive still uses, both stay.
    """
    style = index.identifierResolve(styleId, Message)
    assert isinstance(style, styleClasses)
    header = findStyleHeader(style)
    if not header.is_variation:
        return
    holders, unreadable = findHolders(index, styleId)
    if not unreadable and set(holders) <= {int(header.stylesheet.identifier)}:
        removeStyle(index, registry, styleId, None)


def removeReferences(holder: Message, removed: set[int]) -> None:
    """Take removed drawables out of a sheet, a group or a line connected to one.

    A line keeps its route.
    """
    if isinstance(holder, tsd.ConnectionLineArchive):
        for name in ("connected_from", "connected_to"):
            if getattr(holder, name).identifier in removed:
                holder.ClearField(name)
                holder.ClearField(f"{name}_uuid")  # type: ignore[arg-type]
        return
    assert isinstance(holder, tn.SheetArchive | tsd.GroupArchive)
    listed = (
        holder.drawable_infos if isinstance(holder, tn.SheetArchive)
        else holder.children
    )
    kept = [each.identifier for each in listed if each.identifier not in removed]
    del listed[:]
    listed.extend(tsp.Reference(identifier=each) for each in kept)


def removeArchives(
    index: ArchiveIndex, registry: PackageRegistry, drawables: set[int]
) -> None:
    """Remove drawables' archives, each archive only they refer to, and their styles."""
    references = readReferenceMap(index)
    removed = set(drawables)
    pending = list(removed)
    styles: set[int] = set()
    while pending:
        identifier = pending.pop()
        archiveClass = archiveTypes.get(readArchiveTypeId(index.archive(identifier)))
        if archiveClass is None:
            continue
        body = index.identifierResolve(identifier, archiveClass)
        for target in listMessageReferences(body):
            if target in index.byIdentifier and archiveTypes.get(
                readArchiveTypeId(index.archive(target))
            ) in styleClasses:
                styles.add(target)
                continue
            users = {
                *references.parsed.get(target, ()),
                *references.unreadable.get(target, ()),
            }
            if target in index.byIdentifier and target not in removed and (
                users <= removed
            ):
                removed.add(target)
                pending.append(target)
    holders = {
        holder for each in drawables for holder in references.parsed.get(each, ())
    } - removed
    for identifier in removed:
        registry.archiveRemove(identifier)
    for identifier in holders:
        holder = index.identifierResolve(identifier, Message)
        removeReferences(holder, removed)
        registry.archiveReferencesSet(identifier, holder)
    for identifier in styles - removed:
        removeUnusedVariation(index, registry, identifier)


def removeDrawableArchives(
    document: Document, index: ArchiveIndex, registry: PackageRegistry
) -> None:
    """Remove every drawable the file holds and the model does not, tables aside."""
    held = {
        each.identifier for sheet in document.sheets
        for each, _ in iterateDrawables(sheet.drawables)
    }
    reading = DrawableReading(index, {}, {})
    removed = {
        each.identifier for sheet in document.sheets
        for each in readStoredDrawables(reading, sheet)
        if each.identifier is not None
    } - held
    if removed:
        removeArchives(index, registry, removed)


__all__ = [
    "LookArchive", "findStyleHeader", "findStyleReference", "removeDrawableArchives",
    "removeUnusedVariation",
]
