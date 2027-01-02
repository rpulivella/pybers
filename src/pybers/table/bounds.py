# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A range checked against a table's declared grid, before any cell is touched.

Its own module so that copying, filling and moving import it at the top: the table
needs these too, and reaching them through `cells` made each a cycle.
"""

from typing import TYPE_CHECKING, cast

from pybers.addressing.ranges import CellRange, CellRangeLike, toCellRanges
from pybers.addressing.reference import CellAddress, lastColumn, lastRow
from pybers.addressing.text import ReferenceError
from pybers.errors import Message, composeRejection, nothingWritten
from pybers.validation import isWholeNumber

if TYPE_CHECKING:
    from pybers.table.cells import Table


def listRangePositions(table: Table, address: CellRangeLike) -> list[CellAddress]:
    """Return the positions ranges cover, checking every range before returning any."""
    extent = table.extent
    items = []
    for named in toCellRanges(address):
        item = table._rangeResolve(named)
        if item.rowsUnbounded or item.colsUnbounded:
            if extent is None:
                continue
            item = item.resolve(extent)
        validateRangeInside(table, item)
        items.append(item)
    return [
        position for item in items for position in item if table.isAddressable(position)
    ]


def findCellsMiss(table: Table, cells: CellAddress | CellRange) -> Message | None:
    """Return why a table holds no such cell or range, or None when it does.

    The one place that decides it, for a selection, `table.cell` and a move alike. A
    whole row or column is bounded by the grid first, so only its bounded axis can
    reach outside, and a position a merge covers is no cell.
    """
    extent = table.extent
    rows = "row" if table.rowCount == 1 else "rows"
    columns = "column" if table.colCount == 1 else "columns"
    size = f"{table.rowCount} {rows} by {table.colCount} {columns}"
    if isinstance(cells, CellAddress):
        if extent is None or not extent.covers(cells):
            return composeRejection(
                str(cells), f"is outside {table.name}, which is {size}"
            )
        merge = table.mergeFind(cells)
        if merge is not None and merge.anchor != cells:
            return composeRejection(
                str(cells), f"is covered by the merge {merge.extent}",
                f"Select its anchor, {merge.anchor}",
            )
        return None
    bounded = cells if extent is None else cells.resolve(extent)
    if extent is None or not all(
        corner is not None and extent.covers(corner)
        for corner in (bounded.start, bounded.end)
    ):
        return composeRejection(
            str(cells), f"reaches outside {table.name}, which is {size}"
        )
    return None


def validateRangeInside(table: Table, item: CellRange) -> None:
    """Reject a range with a corner outside a table's declared grid."""
    miss = findCellsMiss(table, item)
    if miss is not None:
        raise ReferenceError(miss)


def resolveBoundedRange(
    table: Table, address: CellRangeLike, action: str
) -> CellRange:
    """Return the one bounded rectangle an address selects, inside a table.

    An unbounded range is rejected rather than bounded by the table, because a block
    that follows the grid as it grows is not a block.
    """
    ranges = toCellRanges(address)
    if len(ranges) != 1:
        raise ReferenceError(composeRejection(
            str(address), f"selects {len(ranges)} blocks. A {action} covers only one",
            notDone=nothingWritten,
        ))
    item = table._rangeResolve(ranges[0])
    if item.rowsUnbounded or item.colsUnbounded:
        raise ReferenceError(composeRejection(
            str(item), "is open on an axis", "Bound its rows and its columns",
            nothingWritten,
        ))
    validateRangeInside(table, item)
    return item


def findGridSizeRejection(rows: object, columns: object) -> Message | None:
    """Return why a table cannot be made with these counts, or None."""
    for axis, count, limit in (
        ("rows", rows, lastRow), ("columns", columns, lastColumn)
    ):
        if not isWholeNumber(count, 1) or cast(int, count) > limit:
            return composeRejection(
                f"A count of {count!r} {axis}", "is not valid",
                f"Provide a whole number from 1 to {limit}", nothingWritten,
            )
    return None
