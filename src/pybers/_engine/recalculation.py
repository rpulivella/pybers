# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The dirty set: the cells that moved, so Numbers recalculates what depends on them.

**Numbers does not recalculate on open**, so an edited cell has to be listed in
`refs_to_dirty` or its dependents keep showing what they last computed. Listing only
the cells that changed is enough: Numbers walks its own dependency graph from
there, across tables and across sheets.
"""

from .._generated import TSCEArchives_pb2 as tsce
from .._persistence.index import ArchiveIndex
from ..errors import WriteError, composeRejection, nothingWritten
from .owners import (
    findCalculationEngine,
    findCalculationEngineHeld,
    readTableOwnerIds,
)


def buildDirtySet(
    edits: dict[int, list[tuple[int, int]]]
) -> tsce.ReferencesToDirtyArchive:
    """Return the archive listing every cell that moved, grouped as Numbers groups them.

    Owners hold columns, columns hold a set of row ranges. Contiguous rows collapse
    into one range, which is how Numbers writes its own, and a run of one omits
    `range_end` rather than repeating the beginning.
    """
    dirty = tsce.ReferencesToDirtyArchive()
    for ownerId, cells in sorted(edits.items()):
        dirty.to_dirty_owner_ids.entries.add(range_begin=ownerId)
        owner = dirty.to_dirty_cells.owner_entries.add()
        owner.owner_id = ownerId
        byColumn: dict[int, list[int]] = {}
        for row, column in sorted(set(cells)):
            byColumn.setdefault(column, []).append(row)
        for column, rows in sorted(byColumn.items()):
            entry = owner.coord_set.column_entries.add()
            entry.column = column
            runs: list[list[int]] = []
            for row in rows:
                if runs and row == runs[-1][1] + 1:
                    runs[-1][1] = row
                else:
                    runs.append([row, row])
            for begin, end in runs:
                added = entry.row_set.entries.add(range_begin=begin)
                if end != begin:
                    added.range_end = end
    return dirty


def readDirtySet(
    dirty: tsce.ReferencesToDirtyArchive,
) -> dict[int, list[tuple[int, int]]]:
    """Return the cells a dirty set lists, in the form `buildDirtySet` takes them."""
    cells: dict[int, list[tuple[int, int]]] = {}
    for owner in dirty.to_dirty_cells.owner_entries:
        listed = cells.setdefault(owner.owner_id, [])
        for entry in owner.coord_set.column_entries:
            for run in entry.row_set.entries:
                end = run.range_end if run.HasField("range_end") else run.range_begin
                listed.extend(
                    (row, entry.column) for row in range(run.range_begin, end + 1)
                )
    return cells


def readAwaitedCells(index: ArchiveIndex) -> dict[int, list[tuple[int, int]]]:
    """Return the cells a file lists for Numbers to recalculate from, by their table.

    Keyed by each table's archive. Numbers empties the list when it saves.
    """
    engine = findCalculationEngineHeld(index)
    if engine is None or not engine.HasField("refs_to_dirty"):
        return {}
    dirty = readDirtySet(
        index.resolve(engine.refs_to_dirty, tsce.ReferencesToDirtyArchive)
    )
    return {
        table: dirty[owner]
        for table, owner in readTableOwnerIds(index, engine).items() if owner in dirty
    }


def requestRecalculation(
    index: ArchiveIndex, written: dict[int, list[tuple[int, int]]]
) -> int:
    """Tell Numbers which cells moved, so it recalculates whatever depends on them.

    **A formula caches its result and opening the document does not refresh it**, so a
    save without this displays arithmetic that disagrees with its own operands, with
    no prompt. Naming the edited cells is enough: Numbers walks its own graph from
    there, transitively and across sheets, which is why this library never evaluates.
    Measured 2026-09-02 both broadly and minimally, in findings-02-formulas.md.
    """
    if not written:
        return 0
    engine = findCalculationEngine(index)
    if not engine.HasField("refs_to_dirty"):
        raise WriteError(composeRejection(
            "The calculation engine", "carries no list of cells awaiting "
            "recalculation, so the cells that changed cannot be marked and the saved "
            "file would show stale formula results (refs_to_dirty)",
            notDone=nothingWritten,
        ))

    ownerIds = readTableOwnerIds(index, engine)
    # Cells an earlier save listed still await Numbers, so they stay listed.
    edits = readDirtySet(
        index.resolve(engine.refs_to_dirty, tsce.ReferencesToDirtyArchive)
    )
    for tableIdentifier, cells in written.items():
        ownerId = ownerIds.get(tableIdentifier)
        if ownerId is None:
            raise WriteError(composeRejection(
                f"The table in archive {tableIdentifier}", "has no entry in the "
                "calculation engine, so the cells edited in it cannot be marked for "
                "recalculation and the saved file would show stale results",
                notDone=nothingWritten,
            ))
        edits.setdefault(ownerId, []).extend(cells)

    index.archiveWrite(engine.refs_to_dirty.identifier, buildDirtySet(edits))
    return sum(len(cells) for cells in edits.values())


__all__ = [
    "buildDirtySet", "readAwaitedCells", "readDirtySet",
    "requestRecalculation",
]
