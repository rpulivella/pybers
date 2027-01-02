# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A block of cells copied to a new anchor in its table, carrying its merges.

Everything is checked before anything is copied, so a rejected copy leaves the
table exactly as it was. Each copied cell refers to the record of the cell it copies,
which a save duplicates whole, and each position of the block takes its source's
borders exactly, as Numbers' paste did in `64b` and `64d`.
No formula outside the copy changes, under either rule. See findings-03-structure.md.

**A copy never overwrites**, its own source included, so the source reads
afterward exactly as it did before.
"""

from typing import TYPE_CHECKING

from pybers.addressing.ranges import CellRange, CellRangeLike
from pybers.addressing.reference import (
    CellReferenceLike,
)
from pybers.addressing.text import ReferenceError
from pybers.errors import composeRejection, nothingWritten
from pybers.formula.relocation import FormulaReferenceRelocation, clampFormulaRanges
from pybers.table.bounds import resolveBoundedRange, validateRangeInside
from pybers.table.fill import copyCellContent
from pybers.table.merges import MergeRange
from pybers.table.relocation import (
    CellsMove,
    findBlockCorners,
    toRelocationRule,
    validateDestinationEmpty,
    validateMergesWhole,
)

if TYPE_CHECKING:
    from pybers.table.cells import Table


def copyCells(
    table: Table,
    source: CellRangeLike,
    anchor: CellReferenceLike,
    references: FormulaReferenceRelocation,
) -> CellRange:
    """Copy a block so its top-left lands on `anchor`, and return where it landed."""
    from pybers.table.cell import Cell

    rule = toRelocationRule(references)
    named = rule is FormulaReferenceRelocation.PRESERVE_NAMED_CELL
    extent = resolveBoundedRange(table, source, "copy")
    landing = table._addressResolve(anchor)
    startRow, startCol, _, _ = findBlockCorners(extent)
    copy = CellsMove(extent, landing.row - startRow, landing.col - startCol)
    destination = copy.destination
    validateRangeInside(table, destination)
    if any(extent.covers(reference) for reference in destination):
        raise ReferenceError(composeRejection(
            str(destination),
            f"overlaps {extent}, the source of the copy",
            notDone=nothingWritten,
        ))
    validateMergesWhole(table, copy, "copy")
    validateDestinationEmpty(table, copy, "copy")

    # Every position, empty ones included, since a paste empties the destination.
    copied = [
        table.cell(reference) for reference in extent
        if table.isAddressable(reference)
    ]
    for reference in destination:
        table._cells.pop(reference, None)
    for cell in copied:
        target = Cell(address=copy.cellMap(cell.address), table=table)
        copyCellContent(target, cell, named)
        if target.formula is not None and not named:
            target.formula = clampFormulaRanges(
                target.formula, target.address, table.rowCount, table.colCount
            )
        table._cells[target.address] = target
    rows, columns = table._rowIdentities, table._columnIdentities
    # Every position, those a merge covers included, as a paste draws them all.
    table._borders.cellBordersMove(
        [
            (
                (rows[reference.row - 1], columns[reference.col - 1]),
                (rows[copy.cellMap(reference).row - 1],
                 columns[copy.cellMap(reference).col - 1]),
            )
            for reference in extent
        ],
        keep=True,
    )
    table.mergeRanges.extend(
        MergeRange(CellRange.fromReferences(
            copy.cellMap(merge.anchor), copy.cellMap(merge.corner)
        ))
        for merge in list(table.mergeRanges) if extent.covers(merge.anchor)
    )
    return destination


__all__ = ["copyCells"]
