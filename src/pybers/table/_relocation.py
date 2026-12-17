# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Cells moved or copied, carried into the tiles and headers that hold them.

**The move is derived, never recorded**, as a structural edit is. Each cell read
from the file remembers where its record sat, so comparing that, after any rows
or columns an edit added or removed, with where the cell is now gives every move.

**A record moves whole**, so its style, format, highlighting and formula keys go
with it, measured 2026-09-23 in `61-move-*`. A row left holding nothing is dropped,
and each track's header counts the records it holds, dropped when it holds none and
carries nothing else, as Numbers left them in `61b-move-styles-cut-pasted`.

**A copied record is duplicated whole** and claims every entry it names, and rich
text is given an entry of its own. A record referring to an entry this library cannot
count is rejected rather than guessed.

Private. Part of the table feature's archive half.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from .._generated import TSTArchives_pb2 as tst
from .._persistence.cells import (
    CellRecord,
    applySlotValue,
    conditionalSlot,
    controlSlot,
    countedFormatSlots,
    displayedKindSlot,
    findSlotValue,
    formulaFlagBit,
    formulaFlagOffset,
    isFormulaBacked,
    listReferenceSlots,
    matchSlot,
    offsetWidth,
)
from .._persistence.index import ArchiveIndex
from .._persistence.metadata import PackageRegistry
from .._persistence.rows import readStoredTiles
from ..addressing.reference import CellAddress, originOffset
from ..color.colors import findNearestFloat32
from ..errors import WriteError, composeFault, composeRejection, nothingWritten
from ..formula._read import readFormula
from ._conditions import readConditionalPlan, writeConditionalCounts
from ._refcounts import countedStyleSlots
from ._structure import countTrackRecords, rowsPerBucket
from ._tiles import (
    TileRange,
    buildTileRange,
    updateRow,
    writeTileRange,
)
from ._tracks import GridMaps
from .cell import Cell
from .cells import Table

# A stored (row, column), counted from zero, mapped to where its cell now sits.
type CellMoves = dict[tuple[int, int], tuple[int, int]]



@dataclass(frozen=True, slots=True)
class CellCopies:
    """Each copied (row, column) mapped to where the record it copies sits, or None.

    None leaves the copied position with no record. A position a merge covers is
    `covered`, since the model cannot say whether a record sits under it, so one
    absent there is copied as absent rather than rejected.
    """

    records: dict[tuple[int, int], tuple[int, int] | None]
    covered: frozenset[tuple[int, int]]

    def __bool__(self) -> bool:
        """Report whether anything is copied."""
        return bool(self.records)

# Each slot a duplicated record may carry: counted on copy, or referring to no entry.
copyableSlots: frozenset[tuple[int, int]] = frozenset({
    *countedStyleSlots, *countedFormatSlots, conditionalSlot, matchSlot,
    (formulaFlagOffset, formulaFlagBit), displayedKindSlot, controlSlot,
})

# Claims every entry a duplicated record names, returning the record to place.
type RecordClaim = Callable[[CellRecord, CellAddress], bytes]


def findCellMoves(table: Table, maps: GridMaps) -> CellMoves:
    """Return every cell whose record sits elsewhere than the cell, after any edit.

    A cell whose stored track an edit removed has no record left to move, which is
    how a merged value carried off its anchor's track is written afresh. A position
    holding no record moves nothing, so a merge's covered cells cost nothing.
    """
    moves: CellMoves = {}
    for reference, cell in table.cells.items():
        origin = cell._origin
        if origin is None:
            continue
        row = maps.rows.storedTrackMap(origin.row - originOffset)
        column = maps.columns.storedTrackMap(origin.col - originOffset)
        if row is None or column is None:
            continue
        landed = (reference.row - originOffset, reference.col - originOffset)
        if (row, column) == landed:
            continue
        moves[(row, column)] = landed
        for down, across in listCoveredOffsets(cell):
            moves[(row + down, column + across)] = (
                landed[0] + down, landed[1] + across
            )
    return moves


def listCoveredOffsets(cell: Cell) -> list[tuple[int, int]]:
    """Return each position the merge a cell anchors covers, as an offset from it.

    A block operation carries every position of its rectangle, and a covered one
    has no model cell, so whatever the file stores there, as an import does, goes
    with the anchor without the model knowing it is there.
    """
    merge = cell.mergeAnchored
    if merge is None:
        return []
    return [
        (covered.row - cell.address.row, covered.col - cell.address.col)
        for covered in merge.extent if covered != merge.anchor
    ]


def findCellCopies(table: Table) -> CellCopies:
    """Return every filled cell and where the record of the cell it copied now sits.

    Keyed by where each source sits in the model, which is where its record sits
    once any move is carried, and copies are carried after moves.
    """
    records: dict[tuple[int, int], tuple[int, int] | None] = {}
    covered: set[tuple[int, int]] = set()
    for reference, cell in table.cells.items():
        copy = cell._copiedFrom
        if copy is None:
            continue
        source = copy.source
        if table.cells.get(source.address) is not source:
            raise WriteError(composeRejection(
                str(cell.reference), "was copied from a "
                "cell its table no longer holds, so there is no record to copy",
                notDone=nothingWritten,
            ))
        stored = source.address
        row, column = reference.row - originOffset, reference.col - originOffset
        top, left = stored.row - originOffset, stored.col - originOffset
        records[(row, column)] = None if source._origin is None else (top, left)
        for down, across in listCoveredOffsets(source):
            records[(row + down, column + across)] = (top + down, left + across)
            covered.add((row + down, column + across))
    return CellCopies(records, frozenset(covered))



@dataclass(frozen=True, slots=True)
class RecordMoves:
    """What moving the records changed: formulas moved, and every track touched."""

    formulas: list[tuple[tuple[int, int], tuple[int, int]]]
    rows: frozenset[int]
    columns: frozenset[int]


def setRecords(
    registry: PackageRegistry,
    store: tst.DataStore,
    tileRange: TileRange,
    removals: Mapping[int, set[int]],
    placements: Mapping[int, dict[int, bytes]],
) -> None:
    """Remove and place records row by row, creating and dropping rows and tiles."""
    tileSize = store.tiles.tile_size
    created = False
    for row in sorted(set(removals) | set(placements)):
        created |= row // tileSize not in tileRange.tiles
        target = tileRange.rowRead(row)
        tile, rowInfo = target.tile, target.info
        placed = placements.get(row, {})
        slots = len(rowInfo.cell_offsets) // offsetWidth
        beyond = [column for column in placed if column >= slots]
        if beyond:
            raise WriteError(composeFault(
                "A record", f"would land in column {min(beyond) + originOffset}, "
                f"past the {slots} offset slots row {row + originOffset} carries",
                nothingWritten,
            ))
        rowInfo.cell_offsets, rowInfo.cell_storage_buffer = updateRow(
            rowInfo.cell_offsets, rowInfo.cell_storage_buffer, target.unit, placed,
            frozenset(removals.get(row, set()) - placed.keys()),
        )
        rowInfo.cell_count = len(target.records)
        if not rowInfo.cell_count:
            tile.rowInfos.remove(rowInfo)
        tile.numrows = len(tile.rowInfos)

    spent = {
        tileid for tileid, tile in tileRange.tiles.items()
        if tileid and not tile.rowInfos
    }
    if created or spent:
        writeTileRange(registry, store, tileRange.tiles, spent)


def moveCellRecords(
    index: ArchiveIndex,
    registry: PackageRegistry,
    store: tst.DataStore,
    moves: Mapping[tuple[int, int], tuple[int, int]],
) -> RecordMoves:
    """Lift every moved record, then set each down where its cell landed.

    Lifted before any is placed, so a block overlapping where it was never
    overwrites a record it has yet to move.
    """
    tileRange = buildTileRange(index, registry, store)
    lifted: dict[tuple[int, int], CellRecord] = {}
    for stored in tileRange.rows:
        for record in stored.records:
            if (stored.row, record.column) in moves:
                lifted[(stored.row, record.column)] = record

    removals: dict[int, set[int]] = {}
    placements: dict[int, dict[int, bytes]] = {}
    for (row, column), record in lifted.items():
        removals.setdefault(row, set()).add(column)
        newRow, newColumn = moves[(row, column)]
        placements.setdefault(newRow, {})[newColumn] = record.raw
    setRecords(registry, store, tileRange, removals, placements)
    return RecordMoves(
        formulas=[
            (stored, moves[stored])
            for stored, record in lifted.items() if isFormulaBacked(record)
        ],
        rows=frozenset(
            track for stored, landed in moves.items()
            for track in (stored[0], landed[0])
        ),
        columns=frozenset(
            track for stored, landed in moves.items()
            for track in (stored[1], landed[1])
        ),
    )


@dataclass(frozen=True, slots=True)
class RecordCopies:
    """What copying the records changed: each record placed, and each it replaced."""

    placed: dict[tuple[int, int], CellRecord]
    displaced: dict[tuple[int, int], CellRecord]


def validateRecordCopyable(record: CellRecord, where: CellAddress) -> None:
    """Reject a record whose duplicate would refer to an entry nobody counted."""
    for at, bit in listReferenceSlots(record.raw):
        if (at, bit) not in copyableSlots:
            raise WriteError(composeRejection(
                str(where), f"refers to an entry through byte {at} bit {bit:#04x}, "
                "which pybers does not identify, so copying it is not supported",
                notDone=nothingWritten,
            ))


def copyCellRecords(
    index: ArchiveIndex,
    registry: PackageRegistry,
    store: tst.DataStore,
    copies: CellCopies,
    claim: RecordClaim,
) -> RecordCopies:
    """Duplicate each copied record where its cell was filled, removing what was there.

    Every record is read before any is placed, so a source that is also filled is
    copied as it stood.
    """
    tileRange = buildTileRange(index, registry, store)
    records = copies.records
    wanted = set(records) | {
        stored for stored in records.values() if stored is not None
    }
    found: dict[tuple[int, int], CellRecord] = {}
    for stored in tileRange.rows:
        for record in stored.records:
            if (stored.row, record.column) in wanted:
                found[(stored.row, record.column)] = record

    missing = [
        stored for landed, stored in records.items()
        if stored is not None and stored not in found and landed not in copies.covered
    ]
    if missing:
        row, column = min(missing)
        raise WriteError(composeFault(
            "A copy", "reads the record at "
            f"{CellAddress(row + originOffset, column + originOffset)}, and the file "
            "holds none there", nothingWritten,
        ))
    placed = {
        landed: found[stored] for landed, stored in records.items()
        if stored is not None and stored in found
    }
    for (row, column), record in placed.items():
        validateRecordCopyable(
            record, CellAddress(row + originOffset, column + originOffset)
        )
    displaced = {landed: found[landed] for landed in records if landed in found}
    removals: dict[int, set[int]] = {}
    placements: dict[int, dict[int, bytes]] = {}
    for row, column in displaced:
        removals.setdefault(row, set()).add(column)
    for (row, column), record in placed.items():
        where = CellAddress(row + originOffset, column + originOffset)
        placements.setdefault(row, {})[column] = claim(record, where)
    setRecords(registry, store, tileRange, removals, placements)
    return RecordCopies(placed, displaced)


def applyConditionChanges(
    index: ArchiveIndex,
    registry: PackageRegistry,
    store: tst.DataStore,
    table: Table,
) -> None:
    """Point each record at a rule holding the conditions its cell now holds.

    A cell holding no conditions keeps whatever rule its record names, since the
    model says nothing about it. Used after a move, where a condition that keeps its
    referenced cell has to change while the rule it came from stays for other cells.
    """
    plan = readConditionalPlan(index, registry, store)
    if plan is None or not plan.rules:
        return
    tiles = readStoredTiles(index, store)
    changed = False
    for walked in tiles:
        replacements = {}
        for record in walked.records:
            key = findSlotValue(record, conditionalSlot)
            cell = table.cells.get(
                CellAddress(walked.row + originOffset, record.column + originOffset)
            )
            if key is None or key not in plan.rules or cell is None:
                continue
            stored = tuple(
                readFormula(rule.predicate.formula)
                for rule in plan.rules[key].rules.rule
            )
            if not cell._conditions or cell._conditions == stored:
                continue
            moved = plan.conditionsKeySet(key, cell._conditions)
            replacements[record.column] = applySlotValue(
                record.raw, conditionalSlot, moved
            )
        if replacements:
            rowInfo = walked.info
            rowInfo.cell_offsets, rowInfo.cell_storage_buffer = updateRow(
                rowInfo.cell_offsets, rowInfo.cell_storage_buffer, walked.unit,
                replacements,
            )
            changed = True
    if changed:
        writeConditionalCounts(plan, tiles)


def isCountOnly(header: tst.HeaderStorageBucket.Header) -> bool:
    """Report whether a header says nothing beyond how many cells its track holds."""
    return (
        header.size == 0
        and header.hidingState == 0
        and not header.HasField("cell_style")
        and not header.HasField("text_style")
    )


def updateHeaderCounts(
    buckets: list[tst.HeaderStorageBucket], tracks: Iterable[int], counts: Counter[int]
) -> None:
    """Recount the headers of the tracks a move touched, adding or dropping them."""
    for track in tracks:
        bucket = buckets[min(track // rowsPerBucket, len(buckets) - 1)]
        header = next((held for held in bucket.headers if held.index == track), None)
        if header is None:
            if counts[track]:
                bucket.headers.add(
                    index=track, size=0, hidingState=0, numberOfCells=counts[track]
                )
        elif counts[track] or not isCountOnly(header):
            header.numberOfCells = counts[track]
        else:
            bucket.headers.remove(header)
    for bucket in buckets:
        bucket.headers.sort(key=lambda held: held.index)


def writeTrackSizes(index: ArchiveIndex, store: tst.DataStore, table: Table) -> None:
    """Store each row's and column's size where it differs from the file's, default 0.

    One given a size gains a header counting its cells, as Numbers writes one.
    """
    placement = table._placement
    counts: tuple[Counter[int], Counter[int]] | None = None
    for axis, references, identities, sizes in (
        (0, list(store.rowHeaders.buckets), table._rowIdentities, placement.rowHeights),
        (1, [store.columnHeaders], table._columnIdentities, placement.columnWidths),
    ):
        buckets = [
            index.resolve(reference, tst.HeaderStorageBucket)
            for reference in references
        ]
        held = {header.index: header for bucket in buckets for header in bucket.headers}
        changed: set[int] = set()
        for track, identity in enumerate(identities):
            size = findNearestFloat32(float(sizes.get(identity, 0)))
            header = held.get(track)
            if (0.0 if header is None else header.size) == size:
                continue
            position = min(track // rowsPerBucket, len(buckets) - 1)
            changed.add(position)
            if header is not None:
                header.size = size
                if isCountOnly(header) and not header.numberOfCells:
                    buckets[position].headers.remove(header)
                continue
            counts = counts or countTrackRecords(index, store)
            buckets[position].headers.add(
                index=track, size=size, hidingState=0, numberOfCells=counts[axis][track]
            )
        for position in changed:
            buckets[position].headers.sort(key=lambda held: held.index)
            index.archiveWrite(references[position].identifier, buckets[position])


def countTrackHeaders(
    index: ArchiveIndex,
    store: tst.DataStore,
    rows: Iterable[int],
    columns: Iterable[int],
) -> None:
    """Recount and write the headers of every track whose records changed."""
    rowCounts, columnCounts = countTrackRecords(index, store)
    rowBuckets = [
        index.resolve(reference, tst.HeaderStorageBucket)
        for reference in store.rowHeaders.buckets
    ]
    updateHeaderCounts(rowBuckets, sorted(rows), rowCounts)
    for reference, bucket in zip(store.rowHeaders.buckets, rowBuckets, strict=True):
        index.archiveWrite(reference.identifier, bucket)
    columnBucket = index.resolve(store.columnHeaders, tst.HeaderStorageBucket)
    updateHeaderCounts([columnBucket], sorted(columns), columnCounts)
    index.archiveWrite(store.columnHeaders.identifier, columnBucket)


def applyCellCopies(
    index: ArchiveIndex,
    registry: PackageRegistry,
    store: tst.DataStore,
    copies: CellCopies,
    claim: RecordClaim,
) -> RecordCopies:
    """Carry every copied cell into its records, headers and highlighting counts."""
    copied = copyCellRecords(index, registry, store, copies, claim)
    countTrackHeaders(
        index, store,
        {row for row, _ in copies.records}, {column for _, column in copies.records},
    )
    plan = readConditionalPlan(index, registry, store)
    if plan is not None and plan.rules:
        writeConditionalCounts(plan, readStoredTiles(index, store))
    return copied



def applyCellMoves(
    index: ArchiveIndex,
    registry: PackageRegistry,
    model: tst.TableModelArchive,
    moves: Mapping[tuple[int, int], tuple[int, int]],
) -> RecordMoves:
    """Carry every moved cell into its records and headers."""
    store = model.base_data_store
    moved = moveCellRecords(index, registry, store, moves)
    countTrackHeaders(index, store, moved.rows, moved.columns)
    return moved


__all__ = [
    "CellCopies",
    "CellMoves",
    "RecordCopies",
    "RecordClaim",
    "RecordMoves",
    "applyCellCopies",
    "applyCellMoves",
    "applyConditionChanges",
    "findCellCopies",
    "listCoveredOffsets",
    "findCellMoves",
]
