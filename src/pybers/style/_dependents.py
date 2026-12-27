# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Find the parts relying on a named style or a font, the walk behind `dependentsFind`.

A style's dependents are the archives referring to it, or to a variation of it, each
named as a person knows it. A font's are the named styles stating it and the
dependents of each unnamed style or variation stating it. The stylesheet listing a
style and the theme's menus offering it are not dependents.

Private. The archive half of the style feature, used by `dependentsFind`, by a
removal, and through `dependentsFind` by `check` and `pybers show`.
"""

from collections.abc import Iterator
from dataclasses import dataclass

from google.protobuf.message import Message

from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSDArchives_pb2 as tsd
from pybers._generated import TSPArchiveMessages_pb2 as tspArchive
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.cells import findSlotValue, paragraphStyleSlot
from pybers._persistence.index import ArchiveIndex, findRoot
from pybers._persistence.types import archiveTypes, readArchiveTypeId
from pybers.addressing.reference import (
    CellAddress,
    CellReference,
    NamedStyleKind,
    NamedStyleReference,
    SheetReference,
    TableReference,
)
from pybers.richtext._read import readRichTextStorages
from pybers.style.dependents import PartDependent, PartDependentKind

# The record type of a rich-text cell, whose value is its payload's key.
richTextType: int = 9


def iterateReferences(message: Message) -> Iterator[tsp.Reference]:
    """Yield every reference a message holds, at any depth."""
    for field, value in message.ListFields():
        if field.message_type is None:
            continue
        for each in value if field.is_repeated else (value,):
            if isinstance(each, tsp.Reference):
                yield each
            else:
                yield from iterateReferences(each)


@dataclass(frozen=True, slots=True)
class ReferenceMap:
    """Every archive's referrers, parsed and not, read once for a document's walks."""

    parsed: dict[int, list[int]]
    unreadable: dict[int, list[int]]


def listArchiveTargets(index: ArchiveIndex, identifier: int) -> set[int]:
    """Return every archive one archive references, as its body or its info declares.

    An archive of a type pybers does not parse declares its references in its info.
    """
    archive = index.archive(identifier)
    archiveClass = archiveTypes.get(readArchiveTypeId(archive))
    if archiveClass is None:
        info = tspArchive.ArchiveInfo()
        info.ParseFromString(archive.infoBytes)
        return {
            target for each in info.message_infos for target in each.object_references
        } - {identifier}
    message = index.identifierResolve(identifier, archiveClass)
    return {int(each.identifier) for each in iterateReferences(message)} - {identifier}


def readReferenceMap(index: ArchiveIndex) -> ReferenceMap:
    """Return the archives referring to each archive, in one pass over the package.

    An archive of a type pybers does not parse declares its references in its info,
    so it is found though it cannot be read or rewritten.
    """
    parsed: dict[int, list[int]] = {}
    unreadable: dict[int, list[int]] = {}
    for identifier, archive in index.byIdentifier.items():
        holding = (
            parsed if readArchiveTypeId(archive) in archiveTypes else unreadable
        )
        for target in listArchiveTargets(index, identifier):
            holding.setdefault(target, []).append(identifier)
    return ReferenceMap(parsed, unreadable)


def findHolders(
    index: ArchiveIndex, target: int, references: ReferenceMap | None = None
) -> tuple[dict[int, Message], list[int]]:
    """Return each parsed archive referring to `target`, and each unparsed one too.

    A save reads the package it is changing, so it passes no map and the references
    are read as they stand.
    """
    found = readReferenceMap(index) if references is None else references
    holders = {
        identifier: index.identifierResolve(
            identifier, archiveTypes[readArchiveTypeId(index.byIdentifier[identifier])]
        )
        for identifier in found.parsed.get(target, [])
    }
    return holders, list(found.unreadable.get(target, []))


def readTableNames(index: ArchiveIndex) -> dict[int, TableReference]:
    """Return a reference to each table, its sheet included, by its model archive."""
    tables: dict[int, TableReference] = {}
    for sheetReference in findRoot(index).sheets:
        sheet = index.resolve(sheetReference, tn.SheetArchive)
        for drawable in sheet.drawable_infos:
            body = index.byIdentifier.get(drawable.identifier)
            if body is None or archiveTypes.get(readArchiveTypeId(body)) is not (
                tst.TableInfoArchive
            ):
                continue
            info = index.resolve(drawable, tst.TableInfoArchive)
            model = index.resolve(info.tableModel, tst.TableModelArchive)
            tables[int(info.tableModel.identifier)] = TableReference(
                sheet=SheetReference(sheet.name), name=model.table_name
            )
    return tables


def listStyleCells(
    index: ArchiveIndex, model: tst.TableModelArchive, keys: set[int],
    slot: tuple[int, int] | None,
) -> list[CellAddress]:
    """Return each cell whose record holds one of `keys` in `slot`, or as its value."""
    from pybers.table._read import iterateCellRecords

    found: list[CellAddress] = []
    for address, record in iterateCellRecords(index, model, None):
        held = (
            findSlotValue(record, slot) if slot is not None
            else record.value if record.typeByte == richTextType else None
        )
        if held in keys:
            found.append(address)
    return found


def findNamedStyleReference(
    style: tswp.ParagraphStyleArchive | tswp.CharacterStyleArchive,
) -> NamedStyleReference:
    """Return the reference a named style archive is reached by."""
    kind = (
        NamedStyleKind.PARAGRAPH if isinstance(style, tswp.ParagraphStyleArchive)
        else NamedStyleKind.CHARACTER
    )
    return NamedStyleReference(kind, style.super.name)


def listStyleDependents(
    index: ArchiveIndex, target: int, references: ReferenceMap
) -> list[PartDependent]:
    """Return each part relying on a style archive or on a variation of it."""
    root = findRoot(index)
    themeId = int(root.theme.identifier)
    infrastructure = {int(root.stylesheet.identifier), themeId}
    tables = readTableNames(index)
    presets = readPresetKinds(index)
    # Read once, and only for a style some text storage holds.
    owners: dict[int, PartDependent] | None = None
    dependents: list[PartDependent] = []
    pending = [target]
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        holders, unreadable = findHolders(index, current, references)
        dependents += [
            PartDependent(PartDependentKind.UNREADABLE) for _ in unreadable
        ]
        for identifier, holder in holders.items():
            if identifier == themeId and countThemeUses(index, current):
                dependents.append(PartDependent(PartDependentKind.THEME))
                continue
            if identifier in infrastructure:
                continue
            match holder:
                case tswp.ParagraphStyleArchive() | tswp.CharacterStyleArchive() if (
                    holder.super.is_variation
                    and holder.super.parent.identifier == current
                ):
                    pending.append(identifier)
                case tswp.ParagraphStyleArchive() | tswp.CharacterStyleArchive() if (
                    holder.super.name
                ):
                    dependents.append(PartDependent(
                        PartDependentKind.NAMED_STYLE, findNamedStyleReference(holder)
                    ))
                case tst.TableModelArchive():
                    dependents.append(PartDependent(
                        PartDependentKind.TABLE, tables.get(identifier)
                    ))
                case tst.TableStyleNetworkArchive():
                    dependents.append(PartDependent(PartDependentKind.TABLE_PRESET))
                case tst.TableDataList():
                    dependents += listStyleListDependents(
                        index, tables, identifier, holder, current
                    )
                case tswp.StorageArchive():
                    if owners is None:
                        owners = readTextOwners(index)
                    dependents += listStorageDependents(
                        index, tables, identifier, holder, owners
                    )
                case _:
                    dependents.append(PartDependent(
                        presets.get(identifier, PartDependentKind.UNREADABLE)
                    ))
    return list(dict.fromkeys(dependents))


def readPresetKinds(index: ArchiveIndex) -> dict[int, PartDependentKind]:
    """Return each text box, shape and line style the theme offers, by its archive."""
    theme = index.resolve(findRoot(index).theme, tn.ThemeArchive)
    presets = theme.super.Extensions[tsd.ThemePresetsArchive.extension]
    return {
        int(each.identifier): kind
        for kind, listed in (
            (PartDependentKind.TEXT_BOX_PRESET, presets.textbox_style_presets),
            (PartDependentKind.SHAPE_PRESET, presets.shape_style_presets),
            (PartDependentKind.LINE_PRESET, presets.line_style_presets),
        )
        for each in listed
    }


def countThemeUses(index: ArchiveIndex, target: int) -> int:
    """Return how many references the theme holds to a style beyond its menu entries."""
    theme = index.resolve(findRoot(index).theme, tn.ThemeArchive)
    presets = theme.super.Extensions[tswp.ThemePresetsArchive.extension]
    menus = (*presets.paragraph_style_presets, *presets.character_style_presets)
    offered = sum(1 for each in menus if each.identifier == target)
    named = sum(1 for each in iterateReferences(theme) if each.identifier == target)
    return named - offered


def listStyleListDependents(
    index: ArchiveIndex, tables: dict[int, TableReference], listId: int,
    dataList: tst.TableDataList, target: int,
) -> list[PartDependent]:
    """Return each cell relying on a style through a table's style list."""
    keys = {int(each.key) for each in dataList.entries
            if each.reference.identifier == target}
    for modelId, reference in tables.items():
        model = index.identifierResolve(modelId, tst.TableModelArchive)
        if model.base_data_store.styleTable.identifier == listId:
            return [
                PartDependent(
                    PartDependentKind.CELL,
                    CellReference(each.row, each.col, table=reference),
                )
                for each in listStyleCells(index, model, keys, paragraphStyleSlot)
            ]
    return []


def readTextOwners(index: ArchiveIndex) -> dict[int, PartDependent]:
    """Return what owns each text storage outside a table, by the storage's archive.

    A drawable's storage is its owned one, found through the drawable reader so the
    reference is the one `pybers show` prints, and a sheet's headers and footers hold
    six storages of their own.
    """
    from pybers.drawable._read import DrawableReading, readDrawables
    from pybers.drawable.drawables import listDrawableReferences

    owners: dict[int, PartDependent] = {}
    reading = DrawableReading(index, {}, {})
    for sheetReference in findRoot(index).sheets:
        sheet = index.resolve(sheetReference, tn.SheetArchive)
        for storage in (*sheet.headers, *sheet.footers):
            owners[int(storage.identifier)] = PartDependent(
                PartDependentKind.HEADER_FOOTER, SheetReference(sheet.name)
            )
        drawables = readDrawables(reading, sheet.drawable_infos)
        for reference, drawable in listDrawableReferences(sheet.name, drawables):
            identifier = drawable.identifier
            if identifier is None or archiveTypes.get(readArchiveTypeId(
                index.byIdentifier[identifier]
            )) is not tswp.ShapeInfoArchive:
                continue
            info = index.identifierResolve(identifier, tswp.ShapeInfoArchive)
            owners[int(info.owned_storage.identifier)] = PartDependent(
                PartDependentKind.DRAWABLE, reference
            )
    return owners


def listStorageDependents(
    index: ArchiveIndex, tables: dict[int, TableReference],
    storageId: int, storage: tswp.StorageArchive, owners: dict[int, PartDependent],
) -> list[PartDependent]:
    """Return the cells whose rich text is this storage, or the part owning it."""
    for modelId, reference in tables.items():
        model = index.identifierResolve(modelId, tst.TableModelArchive)
        keys = {
            key for key, each in readRichTextStorages(
                index, model.base_data_store
            ).items()
            if each is storage
        }
        if keys:
            return [
                PartDependent(
                    PartDependentKind.TEXT_SPAN,
                    CellReference(address.row, address.col, table=reference),
                )
                for address in listStyleCells(index, model, keys, None)
            ]
    return [owners.get(storageId, PartDependent(PartDependentKind.UNREADABLE))]


def listFontNames(index: ArchiveIndex) -> tuple[str, ...]:
    """Return every PostScript name a document's styles state, each once, sorted."""
    return tuple(sorted(
        {style.char_properties.font_name for _, style in iterateTextStyles(index)
         if style.char_properties.font_name},
        key=str.casefold,
    ))


def iterateTextStyles(
    index: ArchiveIndex,
) -> Iterator[tuple[int, tswp.ParagraphStyleArchive | tswp.CharacterStyleArchive]]:
    """Yield each paragraph and character style archive, named or not."""
    for identifier, archive in index.byIdentifier.items():
        match archiveTypes.get(readArchiveTypeId(archive)):
            case tswp.ParagraphStyleArchive:
                yield identifier, index.identifierResolve(
                    identifier, tswp.ParagraphStyleArchive
                )
            case tswp.CharacterStyleArchive:
                yield identifier, index.identifierResolve(
                    identifier, tswp.CharacterStyleArchive
                )
            case _:
                pass


def findFontBoldInUse(index: ArchiveIndex, font: str) -> bool | None:
    """Return the bold flag a style the document holds states beside a font, if any.

    Numbers writes macOS's verdict beside every font it sets, so a flag already in the
    document is that verdict, where pybers could only guess it from the weight.
    """
    for _, style in iterateTextStyles(index):
        properties = style.char_properties
        if properties.font_name == font and properties.HasField("bold"):
            return properties.bold
    return None


def listFontDependents(
    index: ArchiveIndex, font: str, references: ReferenceMap
) -> list[PartDependent]:
    """Return each named style stating a font, and the dependents of each other one."""
    dependents: list[PartDependent] = []
    for identifier, style in iterateTextStyles(index):
        if style.char_properties.font_name != font:
            continue
        if style.super.name and not style.super.is_variation:
            dependents.append(PartDependent(
                PartDependentKind.NAMED_STYLE, findNamedStyleReference(style)
            ))
        else:
            dependents += listStyleDependents(index, identifier, references)
    return list(dict.fromkeys(dependents))


__all__ = [
    "listArchiveTargets",
    "ReferenceMap",
    "findFontBoldInUse",
    "findHolders",
    "iterateReferences",
    "listFontDependents",
    "listFontNames",
    "listStyleDependents",
    "readReferenceMap",
]
