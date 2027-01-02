# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A block of cells repeated across a range, each filled cell a copy of its source.

The block repeats from its own top-left corner, so a range reaching past the
block in any direction takes the source cell at the matching position, and the
block itself keeps what it holds. Everything is checked before any cell changes,
so a rejected fill leaves the table exactly as it was.

Each filled cell refers to the record of the cell it copied, which a save duplicates
whole, so a record's style, format and highlighting fill with its value. Numbers'
drag repeats the same way except where a column continues a series, the case
`CONTINUE_SERIES` covers, in any one direction. See findings-03-structure.md.
"""

from enum import StrEnum
from typing import TYPE_CHECKING

from pybers.addressing.ranges import CellRange, CellRangeLike
from pybers.addressing.reference import CellAddress
from pybers.addressing.text import ReferenceError
from pybers.errors import composeChoiceRejection, composeRejection, nothingWritten
from pybers.formula.relocation import FormulaReferenceRelocation, moveFormula
from pybers.table.bounds import listRangePositions, resolveBoundedRange
from pybers.table.kinds import CellKind
from pybers.table.relocation import findBlockCorners, toRelocationRule
from pybers.table.series import SeedValue, findSeriesContinuation

if TYPE_CHECKING:
    from pybers.table.cell import Cell
    from pybers.table.cells import Table


# Numbers repeats rather than continues a line holding either of these.
seriesBreakingKinds: frozenset[CellKind] = frozenset(
    {CellKind.ERROR, CellKind.RICH_TEXT}
)


class CellValueFill(StrEnum):
    """What each filled value becomes: its source's value, or the series continued."""

    REPEAT_SOURCE_VALUE = "source-value"
    CONTINUE_SERIES = "series"


def toValueRule(values: str) -> CellValueFill:
    """Return the value rule a caller specified, rejecting one pybers lacks."""
    try:
        rule = CellValueFill(values)
    except ValueError as exc:
        raise composeChoiceRejection(
            ReferenceError, values, "a value rule",
            [each.value for each in CellValueFill], nothingWritten,
        ) from exc
    return rule


def validateBlockUnmerged(table: Table, extent: CellRange) -> None:
    """Reject a source block holding any part of a merge, which a fill cannot copy."""
    for merge in table.mergeRanges:
        if any(extent.covers(reference) for reference in merge.extent):
            raise ReferenceError(composeRejection(
                str(extent),
                f"holds part of the merge {merge.extent}. A fill copies no merge",
                notDone=nothingWritten,
            ))


def findSourcePosition(extent: CellRange, target: CellAddress) -> CellAddress:
    """Return the block position a target takes, repeating from the block's corner."""
    top, left, bottom, right = findBlockCorners(extent)
    height, width = bottom - top + 1, right - left + 1
    return CellAddress(
        top + (target.row - top) % height, left + (target.col - left) % width
    )


def findSeriesValues(
    table: Table, extent: CellRange, targets: list[CellAddress]
) -> dict[CellAddress, SeedValue]:
    """Return each filled cell's continued value, rejecting a range not in line with it.

    A block continues down or up its columns, or right or left along its rows, and
    each line of seeds decides for itself whether it begins a series.
    """
    top, left, bottom, right = findBlockCorners(extent)
    down = all(left <= target.col <= right for target in targets)
    across = all(top <= target.row <= bottom for target in targets)
    if not (down or across):
        raise ReferenceError(composeRejection(
            f"A series from {extent}",
            "cannot continue along both its rows and its columns",
            "Fill in line with the block",
            nothingWritten,
        ))
    lines = (
        [[CellAddress(row, column) for row in range(top, bottom + 1)]
         for column in range(left, right + 1)]
        if down else
        [[CellAddress(row, column) for column in range(left, right + 1)]
         for row in range(top, bottom + 1)]
    )
    values: dict[CellAddress, SeedValue] = {}
    for line in lines:
        cells = [table.cell(reference) for reference in line]
        if any(
            cell.formula is not None or cell.kind in seriesBreakingKinds
            for cell in cells
        ):
            continue
        continuation = findSeriesContinuation([cell.value for cell in cells])
        if continuation is None:
            continue
        for target in targets:
            if down and target.col == line[0].col:
                values[target] = continuation(target.row - top)
            elif across and target.row == line[0].row:
                values[target] = continuation(target.col - left)
    return values


def copyCellContent(target: Cell, source: Cell, namedCell: bool) -> None:
    """Give a cell everything another holds, its formulas under the rule specified."""
    from pybers.table.cell import CellCopy

    target._value = source._value
    target._stored = source._stored
    target._formatAsked = source._formatAsked
    target._controlAsked = source._controlAsked
    target._cellStyleAsked = source._cellStyleAsked
    target._paragraphStyleAsked = source._paragraphStyleAsked
    target._storedValue = source._storedValue
    formula, conditions = source.formula, source._conditions
    if namedCell:
        formula = formula and moveFormula(
            formula, source.address, target.address, None, True
        )
        conditions = tuple(
            moveFormula(condition, source.address, target.address, None, True)
            for condition in conditions
        )
    target.formula = formula
    target._conditions = conditions
    # A copy of a pending copy duplicates the record that one will duplicate.
    pending = source._copiedFrom
    target._copiedFrom = CellCopy(source if pending is None else pending.source)


def fillCells(
    table: Table,
    source: CellRangeLike,
    through: CellRangeLike,
    references: FormulaReferenceRelocation,
    values: CellValueFill,
) -> int:
    """Repeat a block across a range, and return how many cells were filled."""
    namedCell = (
        toRelocationRule(references) is FormulaReferenceRelocation.PRESERVE_NAMED_CELL
    )
    rule = toValueRule(values)
    extent = resolveBoundedRange(table, source, "fill")
    validateBlockUnmerged(table, extent)
    targets = [
        position for position in listRangePositions(table, through)
        if not extent.covers(position)
    ]
    continued = (
        findSeriesValues(table, extent, targets)
        if rule is CellValueFill.CONTINUE_SERIES else {}
    )
    for position in targets:
        cell = table.cell(position)
        copyCellContent(
            cell,
            table.cell(findSourcePosition(extent, position)),
            namedCell,
        )
        if position in continued:
            cell._value = continued[position]
    return len(targets)


__all__ = ["CellValueFill", "fillCells"]
