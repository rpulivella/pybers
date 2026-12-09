# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The tile pass: every changed cell of one table written into the tiles holding it.

Walks the tile list rather than the archives, matching the read path exactly, and
opens every list a written or removed record claims, so the counts move with the
records in one pass.

Private. Part of the table feature's archive half.
"""

from dataclasses import dataclass

from .._generated import TSKArchives_pb2 as tsk
from .._generated import TSTArchives_pb2 as tst
from .._persistence import decodeRecord
from .._persistence.cells import (
    CellRecord,
    buildEmptyRecord,
    controlSlot,
    emptyOffset,
    findFormulaKeySlot,
    findSlotValue,
    isFormatChosen,
    isFormulaBacked,
    offsetWidth,
)
from .._persistence.index import ArchiveIndex
from .._persistence.metadata import PackageRegistry
from .._persistence.pool import EntryPool
from .._persistence.rows import StoredTiles, iterateTileRows
from ..absence import UNCHANGED
from ..addressing.reference import CellAddress, originOffset
from ..format._controls import readControls
from ..formula._write import (
    applyFormulaKey,
    buildFormulaRecord,
    classifyFormulaEdit,
    readFormulaPool,
    removeFormulaKey,
    setFormulaKey,
)
from ..formula.nodes import Formula
from ..richtext._read import readRichTextTable
from ..richtext._write import RichTextWrite
from ..style._write import applyCellParagraphStyle, readStylePool, writeStylePool
from ._cellstyles import readSectionVariations, writeAskedCellStyle
from ._conditions import ConditionalPlan, writeConditionalCounts
from ._lines import GridMaps
from ._read import (
    readCellValue,
    readCurrencyCodes,
    readStringTable,
)
from ._records import (
    applyAskedFormat,
    applyAutomaticFormat,
    applyChosenFormat,
    applyTextRecordType,
    buildWrittenRecord,
    findFormatKey,
    findTemplateRecord,
    findWrittenTypeByte,
    plainNumberRecord,
    removeSlots,
)
from ._refcounts import (
    claimStyles,
    copyRichText,
    countFormatClaims,
    listRichTextClaims,
    listStringClaims,
    listStyleClaims,
    moveFormatReferences,
    readCountedPool,
    readFormatPool,
    readRichTextPool,
    readStringPool,
    removeSpentRichText,
    richTextTypeByte,
)
from ._relocation import (
    CellCopies,
    CellMoves,
    applyCellCopies,
    applyCellMoves,
    applyConditionChanges,
)
from ._tiles import (
    buildTileRange,
    createRowStorage,
    moveGridRecords,
    narrowRowSlots,
    updateRow,
    writeTileRange,
)
from .cell import Cell
from .cells import Table
from .kinds import isSameValue


def findRowsNeedingStorage(
    table: Table, firstRow: int, tileSize: int, present: frozenset[int]
) -> list[int]:
    """Return the rows of this tile holding a cell to store that it has no row for.

    Numbers writes a `TileRowInfo` only for a row that holds something, so a table
    declaring ten rows can carry one. A formula written into any of the other nine
    was dropped by the walk over `rowInfos`, and the save reported success.
    """
    wanted = set()
    for reference, cell in table.cells.items():
        row = reference.row - originOffset
        if not cell._isStorageNeeded() or row in present:
            continue
        if firstRow <= row < firstRow + tileSize:
            wanted.add(row)
    return sorted(wanted)


@dataclass(frozen=True, slots=True)
class TableEdits:
    """What one table's write changed, in the terms the engine has to be told.

    `written` drives the dirty set and says a cell moved. `formulaAdded` and
    `formulaRemoved` are a different fact: the calculation engine keeps its own
    register of which cells hold formulas, and a cell that merely changed value
    does not belong in either list.

    **A formula swapped for another is `formulaAdded`**, since the register also
    carries what each formula reads, and the cell now reads something else.
    `tilesCreated` and `listsCreated` say the model now refers to tiles or to a list
    it did not refer to before, so the model must be written.
    """

    written: list[tuple[int, int]]
    formulaAdded: list[tuple[int, int]]
    formulaRemoved: list[tuple[int, int]]
    tilesCreated: bool
    listsCreated: bool = False


def applyFormulaEdit(
    edit: str, raw: bytes, record: CellRecord, cell: Cell, pool: EntryPool[Formula]
) -> bytes:
    """Carry out one cell's formula change against the record and the pool together.

    The two always move as a pair: a key written into a record that the pool does
    not carry refers to nothing, and an entry the pool holds that no record refers to is
    dead weight that `refcount` then lies about.
    """
    if edit == "attach":
        assert cell.formula is not None
        return setFormulaKey(raw, record, pool.keySet(cell.formula))
    if edit == "detach":
        pool.release(record.references[findFormulaKeySlot(record)])
        return removeFormulaKey(raw, record)
    assert cell.formula is not None
    return applyFormulaKey(
        raw,
        record,
        pool.keySet(cell.formula, record.references[findFormulaKeySlot(record)]),
    )


def applyTableEdits(
    index: ArchiveIndex,
    table: Table,
    model: tst.TableModelArchive,
    swallowed: frozenset[tuple[int, int]],
    maps: GridMaps,
    registry: PackageRegistry,
    plan: ConditionalPlan | None,
    moves: CellMoves,
    copies: CellCopies,
) -> TableEdits:
    """Write every changed cell of one table back into the tiles it came from.

    Returns the stored coordinates it wrote, counted from zero, because the
    calculation engine has to be told which cells moved and this is the only place
    that knows. Returning them rather than a count is what lets `refs_to_dirty` name
    exactly the cells that changed.

    Walks the tile list rather than the archives, matching the read path exactly.
    Tile archive identifiers are not in row order, so iterating archives as found
    would write a cell into the wrong row and raise nothing.
    """
    store = model.base_data_store
    tileSize = store.tiles.tile_size

    # Resolved through the same tables the reader used, because a record holds a
    # pooled key rather than its text. Comparing the model's string against that
    # key would make every text cell look edited on every save.
    strings = readStringTable(index, store)
    richText = readRichTextTable(index, store)
    currencyCodes = readCurrencyCodes(index, store)
    pool = readFormulaPool(index, store)
    textPool = readStringPool(index, store)
    # Each list is rewritten only when a written record moved one of its counts.
    formatPool = readFormatPool(index, store)
    formatKeys: dict[bytes, int] = {}
    walkedTiles: list[tuple[int, tst.Tile]] = []
    stylePool = readStylePool(index, registry, store)
    variations = readSectionVariations(index, model)
    richTextPool = (
        readRichTextPool(index, store) if store.HasField("rich_text_table") else None
    )
    controlPool = (
        readCountedPool(index, store.control_cell_spec_table, "control")
        if store.HasField("control_cell_spec_table") else None
    )
    controls = readControls(index, store)

    def findCachedFormatKey(wanted: tsk.FormatStructArchive) -> int | None:
        """Return the key specifying exactly this format, caching the lookup."""
        if formatPool is None:
            return None
        cached = wanted.SerializeToString(deterministic=True)
        if cached not in formatKeys:
            formatKeys[cached] = findFormatKey(formatPool, wanted)
        return formatKeys[cached]

    def findKeyFormat(key: int) -> tsk.FormatStructArchive | None:
        """Return the format entry a key names, or None when the table names none."""
        entry = None if formatPool is None else formatPool.entryFind(key)
        return None if entry is None else entry.format

    def countFormats(
        before: bytes | None, after: bytes | None, where: CellAddress
    ) -> None:
        """Move the format refcounts one written or removed record changed."""
        if formatPool is not None:
            moveFormatReferences(formatPool, before, after, str(where))

    def applyRecordFormat(raw: bytes, cell: Cell) -> bytes:
        """Return a record carrying its cell's format, the one asked for or its bit."""
        asked = cell._formatAsked
        if asked is None:
            return applyChosenFormat(raw, cell)
        return applyAskedFormat(
            raw, asked, cell.value, cell.formula is None, findCachedFormatKey,
            findKeyFormat,
        )

    def applyRecordStyles(raw: bytes, cell: Cell) -> bytes:
        """Return a record specifying the styles its cell wants, or as it was."""
        raw = writeAskedCellStyle(index, stylePool, variations, table, raw, cell)
        asked = cell._paragraphStyleAsked
        if asked is UNCHANGED:
            return raw
        return applyCellParagraphStyle(index, stylePool, raw, asked)

    def releaseRecord(record: CellRecord, reference: CellAddress) -> bool:
        """Release every list entry a removed record names, reporting a formula."""
        countFormats(record.raw, None, reference)
        claimed = (
            (textPool, listStringClaims(record)),
            (stylePool, listStyleClaims(record)),
            (richTextPool, listRichTextClaims(record)),
            (controlPool, listControlClaims(record)),
        )
        for listPool, keys in claimed:
            if listPool is not None:
                for key in keys:
                    listPool.release(key)
        if pool is not None and isFormulaBacked(record):
            pool.release(record.references[findFormulaKeySlot(record)])
            return True
        return False

    def releaseReplaced(record: CellRecord, written: bytes) -> None:
        """Release the control and rich text a rewrite of a record no longer names."""
        after = decodeRecord(record.column, written)
        control = findSlotValue(record, controlSlot)
        if (
            controlPool is not None and control is not None
            and findSlotValue(after, controlSlot) is None
        ):
            controlPool.release(control)
        if richTextPool is not None and after.typeByte != record.typeByte:
            for key in listRichTextClaims(record):
                richTextPool.release(key)

    richWrite = RichTextWrite(
        index, registry, store, stylePool, textPool, richTextPool
    )

    def removeUnshownControl(raw: bytes, cell: Cell) -> bytes:
        """Return the record without a control that cannot show the cell's value."""
        control = findSlotValue(decodeRecord(0, raw), controlSlot)
        shown = None if control is None else controls.get(control)
        if shown is None or shown.showsValue(cell.value):
            return raw
        return applyAutomaticFormat(raw, cell.value, findCachedFormatKey)

    def listControlClaims(record: CellRecord) -> list[int]:
        """Return the control key a record names, if it names one."""
        control = findSlotValue(record, controlSlot)
        return [] if control is None else [control]

    def claimRecord(record: CellRecord, reference: CellAddress) -> bytes:
        """Claim every list entry a duplicated record names, and return it to place."""
        raw = record.raw
        countFormats(None, raw, reference)
        claimed = (
            (textPool, listStringClaims(record)),
            (stylePool, listStyleClaims(record)),
            (controlPool, listControlClaims(record)),
        )
        for listPool, keys in claimed:
            if listPool is not None:
                for key in keys:
                    listPool.claim(key)
        if pool is not None and isFormulaBacked(record):
            pool.claim(record.references[findFormulaKeySlot(record)])
        if richTextPool is not None:
            for key in listRichTextClaims(record):
                duplicate = copyRichText(registry, richTextPool, key)
                raw = applyTextRecordType(raw, richTextTypeByte, duplicate)
                # The tile pass reads values through this table, so it learns the copy.
                richText[duplicate] = richText[key]
                richTextPool.touched = True
        return raw

    restructured = maps.changed
    if restructured:
        covered = buildTileRange(index, registry, store)
        spent = moveGridRecords(store, covered, maps, table, releaseRecord, plan)
        writeTileRange(registry, store, covered.tiles, spent)
    written: list[tuple[int, int]] = []
    formulaAdded: list[tuple[int, int]] = []
    formulaRemoved: list[tuple[int, int]] = []
    if moves:
        carried = applyCellMoves(index, registry, model, moves)
        applyConditionChanges(index, registry, store, table)
        # A structural edit registers every formula afresh, so only a move alone
        # lists the formulas it carried.
        if not restructured:
            formulaRemoved.extend(stored for stored, _ in carried.formulas)
            formulaAdded.extend(landed for _, landed in carried.formulas)
        written.extend(sorted(set(moves) | set(moves.values())))
    if copies:
        # Claimed as each is placed, before any release, so an entry both name
        # never drops to zero.
        copied = applyCellCopies(index, registry, store, copies, claimRecord)
        for (row, column), record in copied.placed.items():
            if isFormulaBacked(record):
                formulaAdded.append((row, column))
        for (row, column), record in copied.displaced.items():
            released = releaseRecord(
                record, CellAddress(row + originOffset, column + originOffset)
            )
            placed = copied.placed.get((row, column))
            if released and (placed is None or not isFormulaBacked(placed)):
                formulaRemoved.append((row, column))
        applyConditionChanges(index, registry, store, table)
        written.extend(sorted(copies.records))

    # Numbers creates a tile where a row lands, so a value or formula in a block of
    # rows no tile stores gains its tile before the walk below, which only visits
    # tiles. Measured from `27b` and the 100,000-row documents, findings-03.
    absentTiles = {
        (reference.row - originOffset) // tileSize
        for reference, cell in table.cells.items()
        if cell._isStorageNeeded()
    } - {entry.tileid for entry in store.tiles.tiles}
    tilesCreated = bool(absentTiles)
    if tilesCreated:
        tileRange = buildTileRange(index, registry, store)
        for tileid in sorted(absentTiles):
            tileRange.tileRead(tileid)
        writeTileRange(registry, store, tileRange.tiles, set())

    for entry in store.tiles.tiles:
        tile = index.resolve(entry.tile, tst.Tile)
        walkedTiles.append((entry.tileid, tile))
        firstRow = entry.tileid * tileSize
        touched = restructured or bool(moves) or bool(copies)

        # Rows the file stores nothing for, materialized before the walk below,
        # which only ever sees a row that already has storage. Doing it here rather
        # than inside the walk keeps `rowInfos` from being mutated while iterated.
        createdRows: set[int] = set()
        if pool is not None:
            stored = frozenset(
                walked.row for walked in iterateTileRows(entry.tileid, tile, tileSize)
            )
            for missing in findRowsNeedingStorage(table, firstRow, tileSize, stored):
                createRowStorage(
                    tile, missing - firstRow, wide=table.colCount > narrowRowSlots
                )
                createdRows.add(missing)
                touched = True

        for walked in iterateTileRows(entry.tileid, tile, tileSize):
            rowInfo, offsetUnit, row = walked.info, walked.unit, walked.row
            replacements: dict[int, bytes] = {}
            removals = frozenset(
                column for (swallowedRow, column) in swallowed if swallowedRow == row
            )
            for record in walked.records:
                reference = CellAddress(
                    row + originOffset, record.column + originOffset
                )
                if (row, record.column) in swallowed:
                    if releaseRecord(record, reference):
                        formulaRemoved.append((row, record.column))
                    continue
                cell = table.cells.get(reference)
                if cell is None:
                    continue
                valueChanged = not isSameValue(
                    readCellValue(record, strings, richText, currencyCodes), cell.value
                )
                edit = classifyFormulaEdit(cell.formula, record, pool)
                chosenChanged = (
                    cell._isFormatChosen() != isFormatChosen(record)
                )
                asked = (
                    cell._formatAsked is not None or cell._controlAsked is not UNCHANGED
                    or cell._cellStyleAsked is not UNCHANGED
                    or cell._paragraphStyleAsked is not UNCHANGED
                    or cell._richTextAsked is not UNCHANGED
                )
                if not (valueChanged or asked or chosenChanged) and edit == "none":
                    continue
                patched = record.raw
                # The value first, so that writing a value OVER a formula still
                # rejects here rather than being masked by the formula edit below.
                # Attaching a formula is a different act and is allowed.
                if valueChanged:
                    patched = removeUnshownControl(
                        buildWrittenRecord(
                            cell, record, textPool, formatFor=findCachedFormatKey,
                            formatOf=findKeyFormat,
                        ),
                        cell,
                    )
                    countFormats(record.raw, patched, reference)
                    releaseReplaced(record, patched)
                if pool is not None and edit != "none":
                    patched = applyFormulaEdit(edit, patched, record, cell, pool)
                    if edit in ("attach", "replace"):
                        formulaAdded.append((row, record.column))
                    elif edit == "detach":
                        formulaRemoved.append((row, record.column))
                if cell._controlAsked is None:
                    removed = removeSlots(patched, {controlSlot})
                    releaseReplaced(decodeRecord(record.column, patched), removed)
                    patched = removed
                finished = applyRecordFormat(patched, cell)
                countFormats(patched, finished, reference)
                replacements[record.column] = richWrite.recordApply(
                    applyRecordStyles(finished, cell), cell,
                    table._paragraphStyleInheritedFind(cell.address),
                )
            present = frozenset(record.column for record in walked.records)
            # A cell the model gave a formula to but the file has no record for.
            # The loop above cannot see these: it walks records, and these have
            # none. Skipped when a merge swallowed the position, which is an
            # absence Numbers means rather than one to fill.
            if pool is not None:
                for column in range(table.colCount):
                    if column in present or (row, column) in swallowed:
                        continue
                    reference = CellAddress(row + originOffset, column + originOffset)
                    cell = table.cells.get(reference)
                    if cell is None:
                        continue
                    if cell.formula is not None:
                        replacements[column] = applyRecordFormat(
                            buildFormulaRecord(pool.keySet(cell.formula)), cell
                        )
                        countFormats(None, replacements[column], reference)
                        replacements[column] = applyRecordStyles(
                            replacements[column], cell
                        )
                        formulaAdded.append((row, column))
                        continue
                    if cell.value is None:
                        if cell._isStorageNeeded():
                            built = applyRecordFormat(buildEmptyRecord(), cell)
                            countFormats(None, built, reference)
                            replacements[column] = applyRecordStyles(built, cell)
                        continue
                    # A value needs a record shaped like one this table already
                    # holds, since its trailing references are keys into the
                    # table's own lists rather than anything derivable.
                    shape = findTemplateRecord(
                        index, store, findWrittenTypeByte(cell.value)
                    )
                    if shape is None:
                        shape = decodeRecord(column, plainNumberRecord)
                    replacements[column] = applyRecordFormat(
                        buildWrittenRecord(
                            cell, shape, textPool, borrowed=True,
                            formatFor=findCachedFormatKey,
                            formatOf=findKeyFormat,
                        ),
                        cell,
                    )
                    countFormats(None, replacements[column], reference)
                    claimStyles(stylePool, replacements[column], str(reference))
                    replacements[column] = richWrite.recordApply(
                        applyRecordStyles(replacements[column], cell), cell,
                        table._paragraphStyleInheritedFind(cell.address),
                    )
            dropped = removals & present
            if not replacements and not dropped:
                continue
            rowInfo.cell_offsets, rowInfo.cell_storage_buffer = updateRow(
                rowInfo.cell_offsets,
                rowInfo.cell_storage_buffer,
                offsetUnit,
                replacements,
                dropped,
            )
            # Corrected only on a row this save created. An edited row carries the
            # count Numbers wrote and this library has never maintained it, so
            # fixing those here would rewrite every golden to no measured benefit.
            if row in createdRows:
                rowInfo.cell_count = sum(
                    1 for column in range(len(rowInfo.cell_offsets) // offsetWidth)
                    if int.from_bytes(
                        rowInfo.cell_offsets[column * offsetWidth:][:offsetWidth],
                        "little",
                    ) != emptyOffset
                )
            written.extend((row, column) for column in replacements)
            touched = True

        if touched:
            index.archiveWrite(entry.tile.identifier, tile)

    tiles = StoredTiles(tileSize, tuple(walkedTiles))
    if plan is not None and restructured:
        writeConditionalCounts(plan, tiles)

    if formatPool is not None and formatPool.touched:
        formatPool.spentRemove(
            tiles, lambda record: countFormatClaims(record.raw).keys()
        )
        index.archiveWrite(store.format_table.identifier, formatPool.dataList)

    if stylePool.touched:
        writeStylePool(index, registry, store, stylePool)

    richTextPool = richWrite.pool
    if richTextPool is not None and richTextPool.touched:
        removeSpentRichText(registry, richTextPool, tiles)
        richTextId = store.rich_text_table.identifier
        index.archiveWrite(
            richTextId, richTextPool.dataList,
            registry.referencesUpdate(richTextId, richTextPool.dataList),
        )

    if controlPool is not None and controlPool.touched:
        # Numbers removed the control no cell named, measured in `63b-fill-menu-down`.
        controlPool.spentRemove(tiles, listControlClaims)
        index.archiveWrite(
            store.control_cell_spec_table.identifier, controlPool.dataList
        )

    if textPool is not None and textPool.touched:
        textPool.spentRemove(tiles, listStringClaims)
        index.archiveWrite(store.stringTable.identifier, textPool.dataList)

    if pool is not None and pool.touched:
        index.archiveWrite(store.formula_table.identifier, pool.dataList)
    return TableEdits(
        written, formulaAdded, formulaRemoved, tilesCreated, richWrite.created
    )


__all__ = [
    "TableEdits",
    "applyTableEdits",
]
