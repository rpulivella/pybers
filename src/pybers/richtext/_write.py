# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Write a cell's rich text: its runs, the styles they follow, and its own storage.

A storage pybers creates contains what Numbers wrote making `117b` A1 rich: the text,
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
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId
from pybers.absence import UNCHANGED
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.richtext._units import toCodeUnitOffset
from pybers.richtext.runs import RichText
from pybers.style._write import (
    ParagraphStyleKey,
    StyleKey,
    addStyles,
    applyCellParagraphStyle,
    applyStyleHeader,
    applyTextStyle,
    buildParagraphVariation,
    buildStyleIdentifierFinder,
    findParagraphStyleIdentifier,
)
from pybers.style.typography import (
    CharacterStyle,
    CharacterStyleApplied,
    ParagraphStyleApplied,
    countStatedProperties,
)
from pybers.table._records import applyTextRecordType
from pybers.table._refcounts import (
    readRichTextPool,
    richTextTypeByte,
    stringTypeByte,
)
from pybers.table.cell import Cell

# The list style a storage points at when its text contains no list.
noListStyleName: str = "None"

type StyleCache = dict[tuple[str, object], int]

noCellPacked: int = 0xFFFFFF
noCellColumn: int = 0x7FFF
noCellRow: int = 0x7FFFFFFF


def findCharacterStyleIdentifier(
    index: ArchiveIndex, applied: CharacterStyleApplied
) -> int:
    """Return the id of the named character style a run follows.

    The id the style was read with is used while the document still has it, since a
    rename keeps the id. Otherwise the style is found by its name.
    """
    known = applied._identifier
    if known is not None and known in index.byIdentifier and readArchiveTypeId(
        index.byIdentifier[known]
    ) == findArchiveTypeId(tswp.CharacterStyleArchive):
        archive = index.identifierResolve(known, tswp.CharacterStyleArchive)
        if not archive.super.is_variation:
            return known
    found = buildStyleIdentifierFinder(index)(tswp.CharacterStyleArchive, applied.name)
    if found is None:
        raise WriteError(composeRejection(
            f"The character style {applied.name!r}", "is not a named style this "
            "document holds", notDone=nothingWritten,
        ))
    return found


def buildCharacterStyleIdentifier(
    index: ArchiveIndex, registry: PackageRegistry, applied: CharacterStyleApplied,
    cache: StyleCache,
) -> int:
    """Return the id a storage uses to point at a run's character style.

    A style with a variation is added to the document first, and runs styled alike
    share it, as three runs share one in `03`.
    """
    root = findCharacterStyleIdentifier(index, applied)
    if applied.variation is None:
        return root
    key = (f"character-{root}", applied.variation)
    if key in cache:
        return cache[key]
    parent = index.identifierResolve(root, tswp.CharacterStyleArchive)
    stylesheetId = int(parent.super.stylesheet.identifier)
    variation: CharacterStyle = applied.variation
    style = tswp.CharacterStyleArchive(
        override_count=countStatedProperties(variation)
    )
    applyStyleHeader(style.super, stylesheetId, root)
    applyTextStyle(
        variation, style.char_properties, buildStyleIdentifierFinder(index),
        parent.char_properties,
    )
    identifier = registry.identifierBuild()
    addStyles(
        index, registry, stylesheetId, [(identifier, style)], [(root, identifier)]
    )
    cache[key] = identifier
    return identifier


def buildParagraphStyleIdentifier(
    index: ArchiveIndex, registry: PackageRegistry, applied: ParagraphStyleApplied,
    cache: StyleCache,
) -> int:
    """Return the id a storage uses to point at a paragraph's style.

    A style with a variation is added to the document first, and paragraphs styled
    alike share it.
    """
    root = findParagraphStyleIdentifier(index, applied)
    key = (f"paragraph-{root}", applied.variation)
    if key not in cache:
        cache[key] = buildParagraphVariation(
            index, registry, ParagraphStyleKey(root, applied.variation),
            buildStyleIdentifierFinder(index),
        )
    return cache[key]


def writeRunTables(
    index: ArchiveIndex, registry: PackageRegistry, storage: tswp.StorageArchive,
    richText: RichText, cache: StyleCache,
) -> None:
    """Write a storage's paragraph and character tables from the model.

    A paragraph in the same style as the one before it is written with no style, and
    so is a run that follows its paragraph, as Numbers writes both.
    """
    text = "".join(storage.text)
    storage.ClearField("table_para_style")
    previous: ParagraphStyleApplied | None = None
    for paragraph in richText.paragraphs:
        entry = storage.table_para_style.entries.add(
            character_index=toCodeUnitOffset(text, paragraph.start)
        )
        style = paragraph.paragraphStyle
        if previous is None or (style.name, style.variation) != (
            previous.name, previous.variation
        ):
            entry.object.identifier = buildParagraphStyleIdentifier(
                index, registry, style, cache
            )
        previous = style
    storage.ClearField("table_char_style")
    if all(run.characterStyle is None for run in richText.runs):
        return
    for run in richText.runs:
        entry = storage.table_char_style.entries.add(
            character_index=toCodeUnitOffset(text, run.start)
        )
        if run.characterStyle is not None:
            entry.object.identifier = buildCharacterStyleIdentifier(
                index, registry, run.characterStyle, cache
            )


def findNoListStyle(index: ArchiveIndex) -> int:
    """Return the id of the list style `None`, for text that is not in a list."""
    found = buildStyleIdentifierFinder(index)(tswp.ListStyleArchive, noListStyleName)
    if found is None:
        raise WriteError(composeRejection(
            "This document", "holds no list style named None, which rich text names",
            notDone=nothingWritten,
        ))
    return found


def buildCellStorage(
    index: ArchiveIndex, registry: PackageRegistry, componentId: int, text: str,
    richText: RichText, cache: StyleCache,
) -> int:
    """Create a cell's storage holding its text and runs, and return its payload's id.

    Its kind is set to `CELL`, since an absent kind means a text box. It does not list
    its stylesheet among the records it depends on, as Numbers does not.
    """
    stylesheetId = int(findRoot(index).stylesheet.identifier)
    storage = tswp.StorageArchive(
        kind=tswp.StorageArchive.CELL, text=[text], in_document=True,
        style_sheet=tsp.Reference(identifier=stylesheetId),
    )
    for table in (storage.table_para_data, storage.table_para_starts,
                  storage.table_para_bidi):
        table.entries.add(character_index=0, first=0, second=0)
    storage.table_list_style.entries.add(
        character_index=0, object=tsp.Reference(identifier=findNoListStyle(index))
    )
    writeRunTables(index, registry, storage, richText, cache)
    storageId = registry.identifierBuild()
    registry.archiveAdd(
        componentId, buildArchive(storageId, storage, weak={stylesheetId}), storage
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
    index: ArchiveIndex, registry: PackageRegistry, payloadId: int,
    richText: RichText, cache: StyleCache,
) -> None:
    """Rewrite the runs of a payload's storage, and leave its other tables alone."""
    payload = index.identifierResolve(payloadId, tst.RichTextPayloadArchive)
    storageId = int(payload.storage.identifier)
    storage = index.identifierResolve(storageId, tswp.StorageArchive)
    writeRunTables(index, registry, storage, richText, cache)
    registry.archiveSet(
        storageId, storage, registry.referencesUpdate(storageId, storage)
    )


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
            root = findParagraphStyleIdentifier(self.index, own)
            self.cache[(f"paragraph-{root}", own.variation)] = int(
                held.reference.identifier
            )
        pool = self.poolFind()
        if richKey is not None:
            payload = pool.entryFind(richKey)
            assert payload is not None
            applyStorageRuns(
                self.index, self.registry, int(payload.rich_text_payload.identifier),
                asked, self.cache,
            )
            return raw
        payloadId = buildCellStorage(
            self.index, self.registry,
            self.registry.component(self.store.rich_text_table.identifier),
            text, asked, self.cache,
        )
        key = pool.entryAdd(payloadId, 1)
        if record.typeByte == stringTypeByte and self.textPool is not None and (
            isinstance(record.value, int)
        ):
            self.textPool.release(record.value)
        return applyTextRecordType(raw, richTextTypeByte, key)


__all__ = [
    "RichTextWrite", "StyleCache", "applyStorageRuns", "buildCellStorage",
    "buildCharacterStyleIdentifier",
    "buildParagraphStyleIdentifier", "findCharacterStyleIdentifier",
    "findNoListStyle", "writeRunTables",
]
