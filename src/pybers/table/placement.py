# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Where a table sits on its sheet, and each of its rows' heights and columns' widths.

A size is keyed by its row's or column's identity rather than its position, so a
structural edit carries every size with its track, and a track with no size takes the
table's default, as a header storing 0 does. A table's width and height are its visible
tracks' sums, since Numbers keeps the frame it stores stale and draws nothing hidden
(findings-07-drawables.md).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from pybers.addressing.ranges import CellRange, CellRangeLike, toCellRanges
from pybers.addressing.text import ReferenceError
from pybers.color.colors import findStoredNumber
from pybers.drawable.drawables import DrawableStyle
from pybers.drawable.geometry import findPosition
from pybers.errors import composeRejection
from pybers.table.tracks import TrackVisibility

if TYPE_CHECKING:
    from pybers.table.cells import Table

# The row height and column width of Numbers' reset, which a created table takes.
resetRowHeight: float = 24.0
resetColumnWidth: float = 72.0
# The narrowest row or column Numbers draws, measured in 41b, 41c and 56k.
leastTrackSize: Decimal = findStoredNumber(Decimal("8.35"))


@dataclass(slots=True)
class TablePlacement:
    """A table's place, locks and order as read, and each sized track by identity."""

    drawableStyle: DrawableStyle = field(default_factory=DrawableStyle)
    rowHeights: dict[int, Decimal] = field(default_factory=dict)
    columnWidths: dict[int, Decimal] = field(default_factory=dict)
    defaultRowHeight: Decimal = Decimal(resetRowHeight)
    defaultColumnWidth: Decimal = Decimal(resetColumnWidth)
    # What hides each hidden row and column, by identity.
    hiddenRows: dict[int, tuple[TrackVisibility, ...]] = field(
        default_factory=dict
    )
    hiddenColumns: dict[int, tuple[TrackVisibility, ...]] = field(
        default_factory=dict
    )

    def styleFind(
        self, rows: Iterable[int], columns: Iterable[int]
    ) -> DrawableStyle:
        """Return the table's drawable style, sized by the rows and columns given."""
        return replace(
            self.drawableStyle,
            width=sum(
                (self.columnWidths.get(each, self.defaultColumnWidth)
                 for each in columns if each not in self.hiddenColumns),
                Decimal(0),
            ),
            height=sum(
                (self.rowHeights.get(each, self.defaultRowHeight)
                 for each in rows if each not in self.hiddenRows),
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


def findTrackSizes(
    sizes: Mapping[int, Decimal], default: Decimal, tracks: Sequence[int],
    total: Decimal,
) -> dict[int, Decimal]:
    """Return every size once the rows or columns given scale to a total, as in Numbers.

    Each scales on its own and stops at `leastTrackSize`, so they can sum to more than
    the total (findings-07-drawables.md).
    """
    current = sum((sizes.get(track, default) for track in tracks), Decimal(0))
    return {**sizes} | {
        track: findStoredNumber(
            max(leastTrackSize, sizes.get(track, default) * total / current)
        )
        for track in tracks
    }


def applyTableSize(
    placement: TablePlacement, rows: Sequence[int], columns: Sequence[int],
    drawableStyle: DrawableStyle,
) -> TablePlacement:
    """Return a placement whose visible tracks take any new width and height."""
    current = placement.styleFind(rows, columns)
    sized = placement
    if drawableStyle.width is not None and drawableStyle.width != current.width:
        assert isinstance(drawableStyle.width, Decimal)
        sized = replace(sized, columnWidths=findTrackSizes(
            sized.columnWidths, sized.defaultColumnWidth,
            [each for each in columns if each not in sized.hiddenColumns],
            drawableStyle.width,
        ))
    if drawableStyle.height is not None and drawableStyle.height != current.height:
        assert isinstance(drawableStyle.height, Decimal)
        sized = replace(sized, rowHeights=findTrackSizes(
            sized.rowHeights, sized.defaultRowHeight,
            [each for each in rows if each not in sized.hiddenRows],
            drawableStyle.height,
        ))
    return sized


def findRangeStyle(table: Table, address: CellRangeLike) -> DrawableStyle:
    """Return the frame of one range of a table, and where its sheet shows it.

    A row or a column spans the whole table, and a merged cell its whole merge.
    """
    from pybers.drawable.placing import findPlacedStyle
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
    placed = findPlacedStyle(table.sheet, table)
    return replace(table._placement, drawableStyle=placed).rangeStyleComputed(
        table._rowIdentities, table._columnIdentities,
        found if merge is None else merge.extent,
    )


__all__ = [
    "TablePlacement", "applyTableSize", "findTrackSizes", "findRangeStyle",
    "leastTrackSize", "resetColumnWidth", "resetRowHeight",
]
