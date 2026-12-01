#!/usr/bin/env python3
"""\
Remove a named style, after finding and naming every part that uses it.

When a person deletes a style in use, Numbers asks for a replacement. Every reference
to the deleted style then points at the replacement, and a variation of it keeps
exactly its own overrides. Numbers removes the style's archive, stylesheet key and menu
entry, and leaves its identifier in the stylesheet's `styles` list (105e to 105i,
findings-06-styles.md).

Private. The archive half of the style feature, used by a save and by a removal's
check.

UPDATES
2026-11-30  Written for PYB-268.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/11/30"

from collections.abc import Iterator

from google.protobuf.message import Message

from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSPArchiveMessages_pb2 as tspArchive
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSSArchives_pb2 as tss
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence.cells import findSlotValue, paragraphStyleSlot
from pybers._persistence.index import ArchiveIndex, findRoot
from pybers._persistence.metadata import PackageRegistry
from pybers._persistence.types import archiveTypes, readArchiveTypeId
from pybers.addressing.reference import (
    CellAddress,
    CellReference,
    SheetReference,
    TableReference,
)
from pybers.errors import WriteError, composeFault, composeRefusal, nothingWritten

# The record type of a rich-text cell, whose value is its payload's key.
richTextType: int = 9
# Characters of a text box's text quoted to identify it in a refusal.
textBoxExcerpt: int = 24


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


def findHolders(index: ArchiveIndex, target: int) -> dict[int, Message]:
    """Return each parsed archive that references `target`, by identifier.

    An archive pybers cannot parse that declares a reference to `target` is refused,
    because pybers could neither name that part nor rewrite it.
    """
    holders: dict[int, Message] = {}
    for identifier, archive in index.byIdentifier.items():
        if identifier == target:
            continue
        styleClass = archiveTypes.get(readArchiveTypeId(archive))
        if styleClass is None:
            info = tspArchive.ArchiveInfo()
            info.ParseFromString(archive.infoBytes)
            if any(target in each.object_references for each in info.message_infos):
                raise WriteError(composeRefusal(
                    formatStylePlace(index, target), "is used by a part pybers cannot "
                    "read, so its replacement cannot be written there",
                    notDone=nothingWritten,
                ))
            continue
        message = index.identifierResolve(identifier, styleClass)
        if any(each.identifier == target for each in iterateReferences(message)):
            holders[identifier] = message
    return holders


def formatStylePlace(index: ArchiveIndex, target: int) -> str:
    """Return a style as a refusal's place, `The paragraph style 'Body'`."""
    paragraph = archiveTypes[readArchiveTypeId(index.byIdentifier[target])] is (
        tswp.ParagraphStyleArchive
    )
    if paragraph:
        name = index.identifierResolve(target, tswp.ParagraphStyleArchive).super.name
        return f"The paragraph style {name!r}"
    name = index.identifierResolve(target, tswp.CharacterStyleArchive).super.name
    return f"The character style {name!r}"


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


def listStyleUsers(index: ArchiveIndex, target: int) -> list[str]:
    """Return a readable name for each part using a style or one of its variations.

    The stylesheet listing the style and the theme menus offering it are not users.
    """
    root = findRoot(index)
    infrastructure = {int(root.stylesheet.identifier), int(root.theme.identifier)}
    tables = readTableNames(index)
    users: list[str] = []
    others: set[int] = set()
    pending = [target]
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        for identifier, holder in findHolders(index, current).items():
            if identifier == int(root.theme.identifier) and countThemeUses(
                index, current
            ):
                users.append("the theme's captions")
                continue
            if identifier in infrastructure:
                continue
            match holder:
                case tswp.ParagraphStyleArchive() | tswp.CharacterStyleArchive() if (
                    holder.super.is_variation
                    and holder.super.parent.identifier == current
                ):
                    pending.append(identifier)
                case tswp.ParagraphStyleArchive() | tswp.CharacterStyleArchive():
                    users.append(f"the style {holder.super.name!r}")
                case tst.TableModelArchive():
                    table = tables.get(identifier, holder.table_name)
                    users.append(f"the table {table}")
                case tst.TableStyleNetworkArchive():
                    users.append("the theme's table preset")
                case tst.TableDataList():
                    users.extend(listStyleListUsers(index, tables, identifier, holder,
                                                   current))
                case tswp.StorageArchive():
                    users.extend(listStorageUsers(index, tables, identifier, holder))
                case _:
                    others.add(identifier)
    named = sorted(set(users))
    if len(others) == 1:
        named.append("another part of the document")
    elif others:
        named.append(f"{len(others)} other parts of the document")
    return named


def countThemeUses(index: ArchiveIndex, target: int) -> int:
    """Return how many references the theme holds to a style beyond its menu entries."""
    theme = index.resolve(findRoot(index).theme, tn.ThemeArchive)
    presets = theme.super.Extensions[tswp.ThemePresetsArchive.extension]
    menus = (*presets.paragraph_style_presets, *presets.character_style_presets)
    offered = sum(1 for each in menus if each.identifier == target)
    named = sum(1 for each in iterateReferences(theme) if each.identifier == target)
    return named - offered


def listStyleListUsers(
    index: ArchiveIndex, tables: dict[int, TableReference], listId: int,
    dataList: tst.TableDataList, target: int,
) -> list[str]:
    """Return each cell using a style through a table's style list."""
    keys = {int(each.key) for each in dataList.entries
            if each.reference.identifier == target}
    for modelId, reference in tables.items():
        model = index.identifierResolve(modelId, tst.TableModelArchive)
        if model.base_data_store.styleTable.identifier == listId:
            cells = listStyleCells(index, model, keys, paragraphStyleSlot)
            return [str(CellReference(each.row, each.col, table=reference))
                    for each in cells]
    return []


def listStorageUsers(
    index: ArchiveIndex, tables: dict[int, TableReference], storageId: int,
    storage: tswp.StorageArchive,
) -> list[str]:
    """Return the cells whose rich text is this storage, or else its text box."""
    for modelId, reference in tables.items():
        model = index.identifierResolve(modelId, tst.TableModelArchive)
        store = model.base_data_store
        if not store.HasField("rich_text_table"):
            continue
        dataList = index.resolve(store.rich_text_table, tst.TableDataList)
        keys = set()
        for entry in dataList.entries:
            payload = index.resolve(entry.rich_text_payload, tst.RichTextPayloadArchive)
            if payload.storage.identifier == storageId:
                keys.add(int(entry.key))
        if keys:
            return [
                f"a run of text in "
                f"{CellReference(address.row, address.col, table=reference)}"
                for address in listStyleCells(index, model, keys, None)
            ]
    text = "".join(storage.text).strip()
    return [f"the text box reading {text[:textBoxExcerpt]!r}"]


def removeStyle(
    index: ArchiveIndex, registry: PackageRegistry, target: int,
    replacement: int | None,
) -> None:
    """Remove a style, pointing every reference to it at `replacement`.

    Its archive, stylesheet key and menu entries are removed. Its identifier stays
    in the stylesheet's `styles` list, where Numbers also leaves it (105e).
    """
    root = findRoot(index)
    stylesheetId = int(root.stylesheet.identifier)
    holders = findHolders(index, target)
    for identifier, holder in holders.items():
        if identifier == stylesheetId:
            continue
        if isinstance(holder, tn.ThemeArchive):
            # The menus drop the style, and every other theme reference is swapped.
            presets = holder.super.Extensions[tswp.ThemePresetsArchive.extension]
            for listed in (
                presets.paragraph_style_presets, presets.character_style_presets
            ):
                kept = [each.identifier for each in listed if each.identifier != target]
                del listed[:]
                listed.extend(tsp.Reference(identifier=each) for each in kept)
        elif replacement is None:
            raise WriteError(composeFault(
                formatStylePlace(index, target), "is still used after the check that "
                "refuses a style in use with no replacement", nothingWritten,
            ))
        for reference in iterateReferences(holder):
            if reference.identifier == target and replacement is not None:
                reference.identifier = replacement
    stylesheet = index.resolve(root.stylesheet, tss.StylesheetArchive)
    for position in reversed(range(len(stylesheet.identifier_to_style_map))):
        if stylesheet.identifier_to_style_map[position].style.identifier == target:
            del stylesheet.identifier_to_style_map[position]
    for entry in stylesheet.parent_to_children_style_map:
        children = [
            each.identifier for each in entry.children if each.identifier != target
        ]
        if entry.parent.identifier == target and replacement is not None:
            entry.parent.identifier = replacement
        del entry.children[:]
        entry.children.extend(tsp.Reference(identifier=each) for each in children)
    # Removed first, so reconciling each holder drops its declared reference.
    registry.archiveRemove(target)
    for identifier, holder in {**holders, stylesheetId: stylesheet}.items():
        registry.archiveReplace(
            identifier, holder, registry.referencesReconcile(identifier, holder)
        )


__all__ = ["listStyleUsers", "removeStyle"]
