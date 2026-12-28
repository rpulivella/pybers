# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table's rows and columns added or removed, carried into every archive indexed by one.

The orchestration of one structural edit's archives, from the track maps `_tracks`
derives. Here: the UID map, the header buckets and their counts, hidden state, the
declared counts and the layout cache. Borders are written by `_borders`, conditional
highlighting in `_conditions`, the merge store in `_merges`, and tiles in the tile
pass of `_edits`, where the lists a removed record releases are already open. The
calculation engine is re-registered by the table save in `_write`, which knows what
every formula reads.

Private. The table feature offers `Table.rowAdd` and its siblings.
"""

from collections import Counter

from .._generated import TSTArchives_pb2 as tst
from .._persistence.index import ArchiveIndex, readUuidValue
from .._persistence.metadata import PackageRegistry
from .._persistence.rows import readStoredTiles
from ..addressing.reference import originOffset
from ._conditions import ConditionalPlan, buildConditionalPlan
from ._merges import moveMergeStore
from ._read import readTrackIdentities
from ._tracks import GridMaps, TrackMap, setUids
from .cells import Table


def countTrackRecords(
    index: ArchiveIndex, store: tst.DataStore, maps: GridMaps | None = None
) -> tuple[Counter[int], Counter[int]]:
    """Return how many records each row and each column holds, through `maps` if given.

    A record on a track the maps remove is not counted.
    """
    rows: Counter[int] = Counter()
    columns: Counter[int] = Counter()
    for stored in readStoredTiles(index, store):
        row = stored.row if maps is None else maps.rows.storedTrackMap(stored.row)
        if row is None:
            continue
        for record in stored.records:
            column = (
                record.column if maps is None
                else maps.columns.storedTrackMap(record.column)
            )
            if column is None:
                continue
            rows[row] += 1
            columns[column] += 1
    return rows, columns


# The rows one bucket of row headers holds, measured 2026-09-21: in a table of
# 100,000 rows, row 65,536 sits in the first bucket and row 65,537 in the second.
rowsPerBucket: int = 65536


def moveHeaders(
    buckets: list[tst.HeaderStorageBucket], tracks: TrackMap, counts: Counter[int]
) -> None:
    """Move each track's header to its new index and bucket, recounting its cells.

    A track added carries no header, which is how Numbers writes one at the default
    size, and a removed track's header goes with it. A header lands in the bucket
    its index falls in, and a table keeping one bucket keeps every header there:
    rows added past 65,536 left `58-buckets-created` with one bucket, where setting
    the row count had created sixteen.
    """
    placed: list[list[tst.HeaderStorageBucket.Header]] = [[] for _ in buckets]
    for bucket in buckets:
        for header in bucket.headers:
            moved = tracks.storedTrackMap(header.index)
            if moved is None:
                continue
            copy = tst.HeaderStorageBucket.Header()
            copy.CopyFrom(header)
            copy.index = moved
            copy.numberOfCells = counts[moved]
            placed[min(moved // rowsPerBucket, len(buckets) - 1)].append(copy)
    for bucket, headers in zip(buckets, placed, strict=True):
        del bucket.headers[:]
        bucket.headers.extend(sorted(headers, key=lambda header: header.index))


def removeHiddenStates(model: tst.TableModelArchive, table: Table) -> None:
    """Drop the hidden state of every track the model no longer holds.

    Keyed by identity, so a track that moved keeps its state untouched.
    """
    identities = set(table._rowIdentities) | set(table._columnIdentities)
    for states in model.hidden_states_owner.hidden_states:
        extents = (states.row_hidden_state_extent, states.column_hidden_state_extent)
        for extent in extents:
            kept = [
                state for state in extent.base_hidden_states
                if readUuidValue(state.row_or_column_uid) in identities
            ]
            if len(kept) == len(extent.base_hidden_states):
                continue
            copies = [
                tst.HiddenStateExtentArchive.RowOrColumnState() for _ in kept
            ]
            for copy, state in zip(copies, kept, strict=True):
                copy.CopyFrom(state)
            del extent.base_hidden_states[:]
            extent.base_hidden_states.extend(copies)


def applyGridStructure(
    index: ArchiveIndex,
    registry: PackageRegistry,
    table: Table,
    info: tst.TableInfoArchive,
    infoIdentifier: int,
    model: tst.TableModelArchive,
    maps: GridMaps,
) -> ConditionalPlan | None:
    """Carry a structural edit into every archive of the table indexed by a track.

    The table model and its info are mutated for the caller to serialize, and the
    archives it points at are written here.
    """
    store = model.base_data_store
    rowCounts, columnCounts = countTrackRecords(index, store, maps)
    # Read before the UID map is rewritten, since a broken rule records the tracks
    # as they were stored.
    storedRows, storedColumns = readTrackIdentities(index, model)
    plan = buildConditionalPlan(
        index, registry, store, maps, table.identifier,
        storedRows, storedColumns,
    )

    uidReference = model.base_column_row_uids
    uids = index.resolve(uidReference, tst.ColumnRowUIDMapArchive)
    setUids(uids, table)
    index.archiveWrite(uidReference.identifier, uids)

    rowBuckets = [
        index.resolve(reference, tst.HeaderStorageBucket)
        for reference in store.rowHeaders.buckets
    ]
    moveHeaders(rowBuckets, maps.rows, rowCounts)
    for reference, bucket in zip(store.rowHeaders.buckets, rowBuckets, strict=True):
        index.archiveWrite(reference.identifier, bucket)
    columnBucket = index.resolve(store.columnHeaders, tst.HeaderStorageBucket)
    moveHeaders([columnBucket], maps.columns, columnCounts)
    index.archiveWrite(store.columnHeaders.identifier, columnBucket)

    model.number_of_rows = table.rowCount
    model.number_of_columns = table.colCount
    removeHiddenStates(model, table)
    moveMergeStore(model, maps)

    # A cache Numbers refills, measured holding column indices that an edit makes
    # stale. A created table carries none, which Numbers rebuilds.
    if info.HasField("layout_engine"):
        cache = info.layout_engine.width_height_cache
        del cache.rows_fitting_entries[:]
        cache.columns_count = table.colCount
        index.archiveWrite(infoIdentifier, info)
    return plan


def listModelFormulas(table: Table) -> list[tuple[int, int]]:
    """Return every cell of the model holding a formula, in stored coordinates."""
    return sorted(
        (reference.row - originOffset, reference.col - originOffset)
        for reference, cell in table.cells.items()
        if cell.formula is not None
    )


__all__ = ["applyGridStructure", "listModelFormulas"]
