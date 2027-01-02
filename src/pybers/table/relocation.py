# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A block of cells moved to a new anchor in its table, carrying its merges.

Everything is checked before anything moves, so a rejected move leaves the table
exactly as it was. What each reference keeps is the caller's to name, since
Numbers performs both rules: see `pybers.formula.relocation`.

**A move never overwrites.** Numbers overwrote the occupied cells a drag landed
on without asking, measured 2026-09-23 in `60e-move-overwrite`, and pybers
rejects the move instead, since that discards a value nobody asked to lose.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pybers.addressing.ranges import CellRange, CellRangeLike
from pybers.addressing.reference import (
    CellAddress,
    CellReference,
    CellReferenceLike,
)
from pybers.addressing.text import ReferenceError
from pybers.errors import composeChoiceRejection, composeRejection, nothingWritten
from pybers.formula.nodes import Formula, FormulaRange, FormulaReference
from pybers.formula.relocation import (
    FormulaBlockMove,
    FormulaReferenceRelocation,
    clampFormulaRanges,
    moveFormula,
)
from pybers.table.bounds import resolveBoundedRange, validateRangeInside

if TYPE_CHECKING:
    from pybers.table.cell import Cell
    from pybers.table.cells import Table


def findBlockCorners(extent: CellRange) -> tuple[int, int, int, int]:
    """Return a bounded block's corners as (startRow, startCol, endRow, endCol)."""
    startRow, startCol = extent.startRow, extent.startCol
    endRow, endCol = extent.endRow, extent.endCol
    if startRow is None or startCol is None or endRow is None or endCol is None:
        raise ReferenceError(composeRejection(
            str(extent),
            "is open on an axis",
            "Bound its rows and its columns",
            nothingWritten,
        ))
    return (startRow, startCol, endRow, endCol)


@dataclass(frozen=True, slots=True)
class CellsMove:
    """A bounded block and how far it travels, each axis counted in lines."""

    source: CellRange
    rowShift: int
    columnShift: int

    @property
    def destination(self) -> CellRange:
        """Return the block where it lands."""
        startRow, startCol, endRow, endCol = self.bounds
        return CellRange(
            startRow + self.rowShift, startCol + self.columnShift,
            endRow + self.rowShift, endCol + self.columnShift,
        )

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        """Return the source block's corners as (startRow, startCol, endRow, endCol)."""
        return findBlockCorners(self.source)

    def cellMap(self, reference: CellAddress) -> CellAddress:
        """Return where a cell lands: moved when the block holds it, else in place."""
        if not self.source.covers(reference):
            return reference
        return CellAddress(
            reference.row + self.rowShift, reference.col + self.columnShift
        )


def toRelocationRule(references: str) -> FormulaReferenceRelocation:
    """Return the rule a caller specified, accepting its spelling as text."""
    try:
        return FormulaReferenceRelocation(references)
    except ValueError as exc:
        raise composeChoiceRejection(
            ReferenceError, references, "a reference rule",
            [each.value for each in FormulaReferenceRelocation], nothingWritten,
        ) from exc


def isCellOccupied(cell: Cell) -> bool:
    """Report whether a cell holds a value, a formula, or a record of formatting."""
    return (
        cell.value is not None or cell.formula is not None or cell._origin is not None
    )


def validateMergesWhole(table: Table, move: CellsMove, action: str) -> None:
    """Reject a block cutting a merge, or landing on one it does not carry."""
    source, destination = move.source, move.destination
    for merge in table.mergeRanges:
        covered = list(merge.extent)
        inside = sum(1 for reference in covered if source.covers(reference))
        if 0 < inside < len(covered):
            raise ReferenceError(composeRejection(
                str(source),
                f"cuts the merge {merge.extent} in two. A {action} takes only a whole "
                "merge",
                notDone=nothingWritten,
            ))
        if inside == 0 and any(destination.covers(reference) for reference in covered):
            raise ReferenceError(composeRejection(
                str(destination),
                f"overlaps the merge {merge.extent}. The {action} would overwrite it",
                notDone=nothingWritten,
            ))


def validateDestinationEmpty(table: Table, move: CellsMove, action: str) -> None:
    """Reject a destination holding anything outside the block itself."""
    for reference in move.destination:
        if move.source.covers(reference):
            continue
        cell = table.cells.get(reference)
        if cell is not None and isCellOccupied(cell):
            raise ReferenceError(composeRejection(
                str(reference),
                f"is occupied. A {action} of {move.source} onto {move.destination} "
                "would overwrite it",
                notDone=nothingWritten,
            ))


def findNamedCellRewrites(
    table: Table, move: CellsMove
) -> dict[int, tuple[Cell, tuple[Formula | None, tuple[Formula, ...]]]]:
    """Return every formula and condition in the document rewritten to keep its cells.

    Worked out before any cell moves, from where each formula sits now. Only this
    table's highlighting is rewritten, since a rule reads only its own table.
    """
    top, left, bottom, right = move.bounds
    blockMove = FormulaBlockMove(
        table.identifier, top, left, bottom, right, move.rowShift, move.columnShift
    )
    tables = (
        [table] if table.document is None
        else [*sheet.tables for sheet in table.document.sheets]
    )
    rewritten: dict[int, tuple[Cell, tuple[Formula | None, tuple[Formula, ...]]]] = {}
    for host in tables:
        inside = host is table
        for reference, cell in host.cells.items():
            landed = move.cellMap(reference) if inside else reference
            formula = cell.formula and moveFormula(
                cell.formula, reference, landed, blockMove, inside
            )
            conditions = cell._conditions
            if inside:
                conditions = tuple(
                    moveFormula(condition, reference, landed, blockMove, True)
                    for condition in conditions
                )
            if formula != cell.formula or conditions != cell._conditions:
                rewritten[id(cell)] = (cell, (formula, conditions))
    return rewritten


def isFormulaReadingVacated(
    formula: Formula, host: CellAddress, inside: bool, table: Table,
    vacated: list[CellAddress],
) -> bool:
    """Report whether a formula reads any position of `table` the move emptied."""
    for node in formula.nodes:
        content = node.content
        if not isinstance(content, FormulaReference | FormulaRange):
            continue
        if isinstance(content, FormulaReference) and (
            content.broken or content.row is None or content.column is None
        ):
            continue
        tableId = content.tableId
        if not (inside if tableId is None else tableId == table.identifier):
            continue
        try:
            target = content.resolve(host)
        except ReferenceError:
            continue
        if isinstance(target, CellReference):
            if target.address in vacated:
                return True
        elif any(target.covers(position) for position in vacated):
            return True
    return False


def findStrandedCells(table: Table, move: CellsMove) -> list[Cell]:
    """Return every cell whose formula reads a position the move left empty.

    That covers a formula left on the old address and a range covering only part
    of the block, each of which now loses a value without raising anything.
    """
    vacated = [
        reference for reference in move.source
        if not move.destination.covers(reference)
    ]
    tables = (
        [table] if table.document is None
        else [*sheet.tables for sheet in table.document.sheets]
    )
    return [
        cell
        for host in tables
        for reference, cell in sorted(
            host.cells.items(), key=lambda item: (item[0].row, item[0].col)
        )
        if cell.formula is not None
        and isFormulaReadingVacated(
            cell.formula, reference, host is table, table, vacated
        )
    ]


def moveCells(
    table: Table,
    source: CellRangeLike,
    anchor: CellReferenceLike,
    references: FormulaReferenceRelocation,
) -> list[Cell]:
    """Move a block so its top-left lands on `anchor`, and return what it strands."""
    from pybers.table.merges import MergeRange

    rule = toRelocationRule(references)
    extent = resolveBoundedRange(table, source, "move")
    landing = table._addressResolve(anchor)
    startRow, startCol, _, _ = findBlockCorners(extent)
    move = CellsMove(extent, landing.row - startRow, landing.col - startCol)
    validateRangeInside(table, move.destination)
    if move.rowShift == 0 and move.columnShift == 0:
        return []
    validateMergesWhole(table, move, "move")
    validateDestinationEmpty(table, move, "move")
    named = rule is FormulaReferenceRelocation.PRESERVE_NAMED_CELL
    rewritten = findNamedCellRewrites(table, move) if named else {}

    moving = [
        cell for reference, cell in table.cells.items() if extent.covers(reference)
    ]
    for cell in moving:
        del table._cells[cell.address]
    for reference in move.destination:
        table._cells.pop(reference, None)
    for cell in moving:
        cell.address = move.cellMap(cell.address)
        table._cells[cell.address] = cell
        if cell.formula is not None and not named:
            cell.formula = clampFormulaRanges(
                cell.formula, cell.address, table.rowCount, table.colCount
            )
    for cell, (formula, conditions) in rewritten.values():
        cell.formula = formula
        cell._conditions = conditions
    rows, columns = table._rowIdentities, table._columnIdentities
    pairs = table._borders.facingPairsRemove(
        rows, columns, [(reference, move.cellMap(reference)) for reference in extent]
    )
    table._borders.cellBordersMove(
        [
            (
                (rows[reference.row - 1], columns[reference.col - 1]),
                (rows[move.cellMap(reference).row - 1],
                 columns[move.cellMap(reference).col - 1]),
            )
            for reference in extent
        ],
        keep=False,
    )
    table._borders.edges.update(pairs)
    table.mergeRanges = [
        MergeRange(CellRange.fromReferences(
            move.cellMap(merge.anchor), move.cellMap(merge.corner)
        )) if extent.covers(merge.anchor) else merge
        for merge in table.mergeRanges
    ]
    return findStrandedCells(table, move)


__all__ = [
    "CellsMove",
    "findBlockCorners",
    "moveCells",
    "validateMergesWhole",
    "validateDestinationEmpty",
    "toRelocationRule",
]
