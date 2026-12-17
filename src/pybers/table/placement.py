# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Where a table sits on its sheet, and each of its rows' heights and columns' widths.

A size is keyed by its line's identity rather than its position, so a structural edit
carries every size with its line, and a line with no size takes the table's default,
as a header storing 0 does. A table's width and height are its lines' sums, since
Numbers keeps the frame it stores stale (findings-07-drawables.md).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from pybers.addressing.ranges import CellRange, CellRangeLike, toCellRanges
from pybers.addressing.text import ReferenceError
from pybers.drawable.drawables import DrawableStyle
from pybers.drawable.geometry import findPosition
from pybers.errors import composeRejection

if TYPE_CHECKING:
    from pybers.table.cells import Table

# The row height and column width of Numbers' reset, which a created table takes.
resetRowHeight: float = 24.0
resetColumnWidth: float = 72.0


@dataclass(slots=True)
class TablePlacement:
    """A table's place, locks and order as read, and each sized line by identity."""

    drawableStyle: DrawableStyle = field(default_factory=DrawableStyle)
    rowHeights: dict[int, Decimal] = field(default_factory=dict)
    columnWidths: dict[int, Decimal] = field(default_factory=dict)
    defaultRowHeight: Decimal = Decimal(resetRowHeight)
    defaultColumnWidth: Decimal = Decimal(resetColumnWidth)

    def styleFind(
        self, rows: Iterable[int], columns: Iterable[int]
    ) -> DrawableStyle:
        """Return the table's drawable style, sized by the rows and columns given."""
        return replace(
            self.drawableStyle,
            width=sum(
                (self.columnWidths.get(each, self.defaultColumnWidth)
                 for each in columns),
                Decimal(0),
            ),
            height=sum(
                (self.rowHeights.get(each, self.defaultRowHeight) for each in rows),
                Decimal(0),
            ),
        )

    def rangeStyleComputed(
        self, rows: Sequence[int], columns: Sequence[int], extent: CellRange
    ) -> DrawableStyle:
        """Return the frame of a range among a table's rows and columns, and its edges.

        A table not yet placed gives the range its size alone.
        """
        start, end = extent.start, extent.end
        assert start is not None and end is not None
        before = self.styleFind(
            rows[:start.row - 1], columns[:start.col - 1]
        )
        size = self.styleFind(
            rows[start.row - 1:end.row], columns[start.col - 1:end.col]
        )
        assert isinstance(before.width, Decimal) and isinstance(before.height, Decimal)
        if before.left is None or before.top is None:
            return DrawableStyle(width=size.width, height=size.height)
        frame = DrawableStyle(
            left=before.left + before.width, top=before.top + before.height,
            width=size.width, height=size.height,
        )
        position: dict[str, Any] = findPosition(frame)
        return replace(frame, **position)


def findRangeStyle(table: Table, address: CellRangeLike) -> DrawableStyle:
    """Return the frame of one range of a table, and where its sheet shows it.

    A row or a column spans the whole table, and a merged cell its whole merge.
    """
    from pybers.table.bounds import validateRangeInside

    ranges = toCellRanges(address)
    if len(ranges) != 1 or table.extent is None:
        raise ReferenceError(composeRejection(
            f"`{address}`", "selects no single range of a table holding cells",
            "Select one range, such as `A3:C3`",
        ))
    found = table._rangeResolve(ranges[0]).resolve(table.extent)
    validateRangeInside(table, found)
    assert found.start is not None
    merge = table.mergeFind(found.start) if found.start == found.end else None
    return table._placement.rangeStyleComputed(
        table._rowIdentities, table._columnIdentities,
        found if merge is None else merge.extent,
    )


__all__ = ["TablePlacement", "findRangeStyle", "resetColumnWidth", "resetRowHeight"]
