# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Write a cell's rich text: its runs, the styles they follow, and its own storage.

A storage pybers creates matches the one Numbers wrote making `117b` A1 rich: the text,
the paragraph and character runs, and the paragraph data, starts, bidi and list tables
at their defaults (findings-04-text.md). Payloads and storages go in the same file as
the table's rich-text list, where Numbers keeps them.
"""

from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSTArchives_pb2 as tst
from pybers._generated import TSWPArchives_pb2 as tswp
from pybers._persistence import decodeRecord
from pybers._persistence.cells import findSlotValue, paragraphStyleSlot
from pybers._persistence.index import ArchiveIndex, findRoot
from pybers._persistence.metadata import PackageRegistry, buildArchive
from pybers._persistence.pool import EntryPool
from pybers.absence import UNCHANGED
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.richtext._units import toCodeUnitOffset
from pybers.richtext.tree import RichText, findParagraphSlices, findSpanSlices
from pybers.style._write import (
    StyleKey,
    applyCellParagraphStyle,
    buildStyleIdentifierFinder,
    buildStyleVariation,
    findNamedStyleIdentifier,
)
from pybers.style.typography import (
    CharacterStyleApplied,
    ParagraphStyleApplied,
    noStyleName,
)
from pybers.table._read import richTextTypeByte, stringTypeByte
from pybers.table._records import applyTextRecordType
from pybers.table._refcounts import readRichTextPool
from pybers.table.cell import Cell

type StyleCache = dict[tuple[int, object], int]

noCellPacked: int = 0xFFFFFF
noCellColumn: int = 0x7FFF
noCellRow: int = 0x7FFFFFFF


def findStoredStyle(
    index: ArchiveIndex, registry: PackageRegistry,
    applied: ParagraphStyleApplied | CharacterStyleApplied, cache: StyleCache,
) -> int:
    """Return the id a storage uses to reference a paragraph's or a span's style.

    A style with a variation is added to the document first, and parts styled alike
    share it, as three runs share one in `03`.
    """
    key = (findNamedStyleIdentifier(index, applied), applied.variation)
    if key not in cache:
        cache[key] = buildStyleVariation(
            index, registry, key[0], applied.variation,
            buildStyleIdentifierFinder(index),
        )
    return cache[key]


def writeRunTables(
    index: ArchiveIndex, registry: PackageRegistry, storage: tswp.StorageArchive,
    richText: RichText, cache: StyleCache,
) -> None:
    """Write a storage's paragraph and character tables from the model.

    A paragraph in the same style as the one before it is written with no style, and
    so is a run that follows its paragraph, as Numbers writes both. Neighboring spans
    of one style become one run, even across a paragraph break, since Numbers never
    restates an unchanged style (docs/decisions.md).
    """
    text = richText.text
    storage.ClearField("table_para_style")
    previous: ParagraphStyleApplied | None = None
    runs: list[tuple[int, CharacterStyleApplied | None]] = []
    for paragraph, place in findParagraphSlices(richText):
        entry = storage.table_para_style.entries.add(
            character_index=toCodeUnitOffset(text, place.start)
        )
        style = paragraph.paragraphStyle
        if previous is None or (style.name, style.variation) != (
            previous.name, previous.variation
        ):
            entry.object.identifier = findStoredStyle(index, registry, style, cache)
        previous = style
        for span, where in findSpanSlices(paragraph, place.start):
            if not runs or runs[-1][1] != span.characterStyle:
                runs.append((where.start, span.characterStyle))
    storage.ClearField("table_char_style")
    if all(characterStyle is None for _, characterStyle in runs):
        return
    for start, characterStyle in runs:
        entry = storage.table_char_style.entries.add(
            character_index=toCodeUnitOffset(text, start)
        )
        if characterStyle is not None:
            entry.object.identifier = findStoredStyle(
                index, registry, characterStyle, cache
            )


def findNoListStyle(index: ArchiveIndex) -> int:
    """Return the id of the list style `None`, for text that is not in a list."""
    found = buildStyleIdentifierFinder(index)(tswp.ListStyleArchive, noStyleName)
    if found is None:
        raise WriteError(composeRejection(
            "This document", "holds no list style named None, which rich text names",
            notDone=nothingWritten,
        ))
    return found


def buildEmptyStorage(
    kind: tswp.StorageArchive.KindType.ValueType | None, stylesheetId: int,
    listStyleId: int,
) -> tswp.StorageArchive:
    """Return a storage with no text, for a cell, a header or footer, or a drawable.

    A drawable's has no kind, and is the only one with a drop cap entry.
    """
    storage = tswp.StorageArchive(in_document=True)
    storage.style_sheet.identifier = stylesheetId
    storage.table_list_style.entries.add(character_index=0).object.identifier = (
        listStyleId
    )
    for table in (storage.table_para_data, storage.table_para_starts,
                  storage.table_para_bidi):
        table.entries.add(character_index=0, first=0, second=0)
    if kind is None:
        storage.table_drop_cap_style.entries.add(character_index=0)
    else:
        storage.kind = kind
    return storage


def buildTextStorage(
    index: ArchiveIndex, registry: PackageRegistry,
    kind: tswp.StorageArchive.KindType.ValueType | None, richText: RichText,
    cache: StyleCache,
) -> tswp.StorageArchive:
    """Return a storage with the given text and styles."""
    storage = buildEmptyStorage(
        kind, int(findRoot(index).stylesheet.identifier), findNoListStyle(index)
    )
    if richText.text:
        storage.text.append(richText.text)
    writeRunTables(index, registry, storage, richText, cache)
    return storage


def createTextStorage(
    index: ArchiveIndex, registry: PackageRegistry, componentId: int,
    kind: tswp.StorageArchive.KindType.ValueType | None, richText: RichText,
    cache: StyleCache,
) -> int:
    """Add a storage with the given text and styles, and return its id.

    As in Numbers, it does not list its stylesheet among the records it depends on.
    """
    storage = buildTextStorage(index, registry, kind, richText, cache)
    storageId = registry.identifierBuild()
    registry.archiveAdd(componentId, buildArchive(
        storageId, storage, weak={int(storage.style_sheet.identifier)}
    ), storage)
    return storageId


def buildCellStorage(
    index: ArchiveIndex, registry: PackageRegistry, componentId: int,
    richText: RichText, cache: StyleCache,
) -> int:
    """Create a cell's storage holding its text and runs, and return its payload's id.

    Its kind is set to `CELL`, since an absent kind means a text box.
    """
    storageId = createTextStorage(
        index, registry, componentId, tswp.StorageArchive.CELL, richText, cache
    )
    payload = tst.RichTextPayloadArchive(storage=tsp.Reference(identifier=storageId))
    # All 134 payloads in the tests carry this value, which means no cell.
    payload.cellid.packedData = noCellPacked
    payload.cellid.expanded_coord.column = noCellColumn
    payload.cellid.expanded_coord.row = noCellRow
    payloadId = registry.identifierBuild()
    registry.archiveAdd(componentId, buildArchive(payloadId, payload), payload)
    return payloadId


def applyStorageRuns(
    index: ArchiveIndex, registry: PackageRegistry, storageId: int,
    richText: RichText, cache: StyleCache,
) -> None:
    """Rewrite a storage's styles, and leave its text and other tables unchanged."""
    storage = index.identifierResolve(storageId, tswp.StorageArchive)
    writeRunTables(index, registry, storage, richText, cache)
    registry.archiveReferencesSet(storageId, storage)


class RichTextWrite:
    """Write the rich text that edits gave to cells in one table.

    A style it stores is shared by every cell that needs it. `created` is true if the
    table had no rich-text list and one was created, so the table model must be saved
    too (findings-10-creation.md).
    """

    def __init__(
        self, index: ArchiveIndex, registry: PackageRegistry, store: tst.DataStore,
        stylePool: EntryPool[StyleKey], textPool: EntryPool[str] | None,
        pool: EntryPool[int] | None,
    ) -> None:
        self.index, self.registry, self.store = index, registry, store
        self.stylePool, self.textPool, self.pool = stylePool, textPool, pool
        self.cache: StyleCache = {}
        self.created = False

    def poolFind(self) -> EntryPool[int]:
        """Return the table's rich-text list, creating it where the table has none."""
        if self.pool is None:
            dataList = tst.TableDataList(
                listType=tst.TableDataList.RICH_TEXT_PAYLOAD, nextListID=1
            )
            identifier = self.registry.identifierBuild()
            self.registry.componentAdd(
                buildArchive(identifier, dataList), "Tables/DataList", dataList
            )
            self.store.rich_text_table.identifier = identifier
            self.pool = readRichTextPool(self.index, self.store)
            self.created = True
        self.pool.touched = True
        return self.pool

    def recordApply(
        self, raw: bytes, cell: Cell, section: ParagraphStyleApplied
    ) -> bytes:
        """Return a cell's record holding the rich text a write gave it, or plain text.

        The record's paragraph style is the first paragraph's, or none where the
        cell's section supplies that style, as `117b` A1 and D1 show.
        """
        asked, text = cell._richTextAsked, cell.value
        if asked is UNCHANGED or not isinstance(text, str):
            return raw
        record = decodeRecord(0, raw)
        richKey = (
            record.value if record.typeByte == richTextTypeByte
            and isinstance(record.value, int) else None
        )
        if asked is None:
            if richKey is None or self.textPool is None:
                return raw
            self.poolFind().release(richKey)
            return applyTextRecordType(
                raw, stringTypeByte, self.textPool.keySet(text, None)
            )
        first = asked.paragraphs[0].paragraphStyle
        own = None if (first.name, first.variation) == (
            section.name, section.variation
        ) else first
        raw = applyCellParagraphStyle(self.index, self.stylePool, raw, own)
        slot = findSlotValue(decodeRecord(0, raw), paragraphStyleSlot)
        held = None if slot is None else self.stylePool.entryFind(slot)
        if own is not None and held is not None:
            # Numbers points the record and the storage at the same stored style.
            self.cache[(findNamedStyleIdentifier(self.index, own), own.variation)] = (
                int(held.reference.identifier)
            )
        pool = self.poolFind()
        if richKey is not None:
            payload = pool.entryFind(richKey)
            assert payload is not None
            stored = self.index.resolve(
                payload.rich_text_payload, tst.RichTextPayloadArchive
            )
            applyStorageRuns(
                self.index, self.registry, int(stored.storage.identifier), asked,
                self.cache,
            )
            return raw
        payloadId = buildCellStorage(
            self.index, self.registry,
            self.registry.component(self.store.rich_text_table.identifier),
            asked, self.cache,
        )
        key = pool.entryAdd(payloadId, 1)
        if record.typeByte == stringTypeByte and self.textPool is not None and (
            isinstance(record.value, int)
        ):
            self.textPool.release(record.value)
        return applyTextRecordType(raw, richTextTypeByte, key)


__all__ = [
    "RichTextWrite", "StyleCache", "applyStorageRuns", "buildCellStorage",
    "buildEmptyStorage", "buildTextStorage", "createTextStorage",
    "findStoredStyle",
    "findNoListStyle", "writeRunTables",
]
