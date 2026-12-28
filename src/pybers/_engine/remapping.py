# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The cell-keyed engine records a structural edit or a moved block carries.

No registration rewrites them.
"""

from collections.abc import Callable, Mapping
from typing import Protocol

from .._generated import TSCEArchives_pb2 as tsce
from ..errors import WriteError, composeRejection, nothingWritten


class StoredTrackMapping(Protocol):
    """Where each stored row, or each stored column, of a table lands after an edit.

    Named here as a shape rather than imported, so the engine knows no table type.
    """

    @property
    def growth(self) -> int:
        """Return how many tracks the edit added, less how many it removed."""
        ...

    def storedTrackMap(self, track: int) -> int | None:
        """Return where one stored track lands, or None when the edit removed it."""
        ...

    def isStoredSpanCut(self, begin: int, end: int) -> bool:
        """Report whether the edit removes a track of a span or adds one inside it."""
        ...


def validateEngineStateMovable(
    dependencies: tsce.FormulaOwnerDependenciesArchive, name: str
) -> None:
    """Reject engine state keyed by cell that a structural edit does not move."""
    if dependencies.whole_owner_dependencies.dependent_cells.ByteSize():
        raise WriteError(composeRejection(
            repr(name), "holds a formula the engine records as reading the whole "
            "table, and moving that record is not supported", notDone=nothingWritten,
        ))


# Where a stored (row, column) lands, or None when its cell is gone.
type CellMapping = Callable[[int, int], tuple[int, int] | None]

# Whether an edit cuts a spill anchored at (row, column) of a height and width.
type SpillCut = Callable[[int, int, int, int], bool]


def moveCoordinateSet(
    coordinates: tsce.CellCoordSetArchive, mapCell: CellMapping
) -> None:
    """Move every cell a set lists, dropping those whose cell is gone.

    The set is columns, each holding row ranges, which is how `NOW()` and `RAND()`
    are recorded in `57-structure-rejections-base`.
    """
    moved: dict[int, set[int]] = {}
    for entry in coordinates.column_entries:
        for extent in entry.row_set.entries:
            begin = extent.range_begin
            last = extent.range_end if extent.HasField("range_end") else begin
            for stored in range(begin, last + 1):
                landed = mapCell(stored, entry.column)
                if landed is not None:
                    moved.setdefault(landed[1], set()).add(landed[0])
    del coordinates.column_entries[:]
    for column in sorted(moved):
        entry = coordinates.column_entries.add()
        entry.column = column
        for row in sorted(moved[column]):
            entry.row_set.entries.add(range_begin=row)


def moveSpills(
    dependencies: tsce.FormulaOwnerDependenciesArchive,
    mapCell: CellMapping,
    isSpillCut: SpillCut,
    name: str,
) -> None:
    """Move each spill with its formula, rejecting an edit that cuts one.

    **Numbers re-flows a spill cut by an edit**, measured 2026-09-21 in
    `57-engine-row-inserted`: a row added inside `SEQUENCE(3)` left the spilled
    cells where they were and moved the row below instead. Following that means
    evaluating the formula. An edit outside a spill moves it whole, as
    `57-engine-column-inserted` moved `C4:D4` to `D4:E4`, which is ordinary movement.
    """
    for spill in dependencies.spill_range_sizes.spills:
        if isSpillCut(
            spill.coordinate.row, spill.coordinate.column,
            spill.spill_size.num_rows or 1, spill.spill_size.num_columns or 1,
        ):
            raise WriteError(composeRejection(
                repr(name), "has an edit landing inside a formula's spill, and "
                "re-flowing a spill, which Numbers does by evaluating its formula, is "
                "not supported", notDone=nothingWritten,
            ))
    # A moved spill is listed first, as Numbers listed it in both measurements
    # where one moved and one stayed.
    moved: list[tsce.CellSpillSizesArchive.SpillForCell] = []
    stayed: list[tsce.CellSpillSizesArchive.SpillForCell] = []
    for spill in dependencies.spill_range_sizes.spills:
        landed = mapCell(spill.coordinate.row, spill.coordinate.column)
        assert landed is not None
        copy = tsce.CellSpillSizesArchive.SpillForCell()
        copy.CopyFrom(spill)
        copy.coordinate.row, copy.coordinate.column = landed
        unchanged = landed == (spill.coordinate.row, spill.coordinate.column)
        (stayed if unchanged else moved).append(copy)
    del dependencies.spill_range_sizes.spills[:]
    dependencies.spill_range_sizes.spills.extend(moved + stayed)


def moveCellErrors(
    dependencies: tsce.FormulaOwnerDependenciesArchive, mapCell: CellMapping
) -> None:
    """Move each error with its cell, or drop it with a removed one.

    The errors' text is left for the recalculation every moved formula is marked for.
    """
    errors = dependencies.cell_errors
    for field in ("errors", "enhanced_errors"):
        entries = getattr(errors, field)
        kept = []
        for entry in entries:
            landed = mapCell(entry.coordinate.row, entry.coordinate.column)
            if landed is None:
                continue
            entry.coordinate.row, entry.coordinate.column = landed
            kept.append(entry)
        copies = [type(entry)() for entry in kept]
        for copy, entry in zip(copies, kept, strict=True):
            copy.CopyFrom(entry)
        del entries[:]
        entries.extend(copies)


def moveOwnerCells(
    dependencies: tsce.FormulaOwnerDependenciesArchive,
    mapCell: CellMapping,
    isSpillCut: SpillCut,
    name: str,
) -> None:
    """Move the engine's cell-keyed records: volatile cells, spills and errors."""
    validateEngineStateMovable(dependencies, name)
    volatile = dependencies.volatile_dependencies
    for kind in (
        "volatile_time_cells", "volatile_random_cells", "volatile_locale_cells",
        "volatile_sheet_table_name_cells", "volatile_remote_data_cells",
    ):
        moveCoordinateSet(getattr(volatile, kind), mapCell)
    moveSpills(dependencies, mapCell, isSpillCut, name)
    moveCellErrors(dependencies, mapCell)


def moveOwnerCoordinatesByLines(
    dependencies: tsce.FormulaOwnerDependenciesArchive,
    rows: StoredTrackMapping,
    columns: StoredTrackMapping,
    name: str,
) -> None:
    """Move the engine's cell-keyed records through rows or columns added or removed.

    The table's own extent follows its size as well.
    """
    def mapCell(row: int, column: int) -> tuple[int, int] | None:
        movedRow, movedColumn = rows.storedTrackMap(row), columns.storedTrackMap(column)
        if movedRow is None or movedColumn is None:
            return None
        return (movedRow, movedColumn)

    def isSpillCut(row: int, column: int, height: int, width: int) -> bool:
        return rows.isStoredSpanCut(row, row + height - 1) or columns.isStoredSpanCut(
            column, column + width - 1
        )

    moveOwnerCells(dependencies, mapCell, isSpillCut, name)
    # A created table's owner carries no extent until Numbers saves it.
    extents = [
        extent
        for spanning in (
            dependencies.spanning_column_dependencies,
            dependencies.spanning_row_dependencies,
        )
        for extent, held in (
            (
                spanning.total_range_for_table,
                spanning.HasField("total_range_for_table"),
            ),
            (spanning.body_range_for_table, spanning.HasField("body_range_for_table")),
        )
        if held and extent.ByteSize()
    ]
    for extent in extents:
        extent.bottom_right_row += rows.growth
        extent.bottom_right_column += columns.growth


def moveOwnerCoordinates(
    dependencies: tsce.FormulaOwnerDependenciesArchive,
    moves: Mapping[tuple[int, int], tuple[int, int]],
    name: str,
) -> None:
    """Move the engine's cell-keyed records with cells moved as a block."""
    def mapCell(row: int, column: int) -> tuple[int, int] | None:
        return moves.get((row, column), (row, column))

    def isSpillCut(row: int, column: int, height: int, width: int) -> bool:
        cells = [
            (row + down, column + across)
            for down in range(height) for across in range(width)
        ]
        carried = sum(1 for cell in cells if cell in moves)
        return 0 < carried < len(cells)

    moveOwnerCells(dependencies, mapCell, isSpillCut, name)


__all__ = [
    "StoredTrackMapping",
    "moveOwnerCoordinates",
    "moveOwnerCoordinatesByLines",
]
