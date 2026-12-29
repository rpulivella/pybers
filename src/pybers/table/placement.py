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

from pybers.absence import UNDETERMINED
from pybers.addressing.ranges import CellRange, CellRangeLike, toCellRanges
from pybers.addressing.reference import CellAddress
from pybers.addressing.text import ReferenceError
from pybers.color.colors import findStoredNumber
from pybers.drawable.drawables import AUTO, DrawableStyle
from pybers.drawable.geometry import findPosition
from pybers.errors import composeRejection
from pybers.table.tracks import TrackVisibility, minTrackSize

if TYPE_CHECKING:
    from pybers.table.cells import Table

# The row height and column width of Numbers' reset, which a created table takes.
resetRowHeight: float = 24.0
resetColumnWidth: float = 72.0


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

    def widthFind(self, columns: Iterable[int]) -> Decimal:
        """Return the width of the columns given, a hidden one taking none."""
        return sum(
            (self.columnWidths.get(each, self.defaultColumnWidth)
             for each in columns if each not in self.hiddenColumns), Decimal(0),
        )

    def styleFind(
        self, rows: Iterable[int], columns: Iterable[int],
        heights: Mapping[int, Decimal | UNDETERMINED] = frozendict(),
    ) -> DrawableStyle:
        """Return the table's drawable style, sized by the rows and columns given.

        Its height is `AUTO` while a visible row states none and `heights`, each
        row's as drawn, does not know it.
        """
        drawn = [
            self.rowHeights.get(each, heights.get(each, UNDETERMINED))
            for each in rows if each not in self.hiddenRows
        ]
        known = [each for each in drawn if each is not UNDETERMINED]
        return replace(
            self.drawableStyle, width=self.widthFind(columns),
            height=AUTO if len(known) < len(drawn) else sum(known, Decimal(0)),
        )

    def heightReservedFind(self, rows: Iterable[int]) -> Decimal:
        """Return the height rows take by what each states, else the table's default.

        What a file stores, so one saved without a font here holds the same bytes.
        """
        return sum(
            (self.rowHeights.get(each, self.defaultRowHeight)
             for each in rows if each not in self.hiddenRows), Decimal(0),
        )

    def rangeStyleComputed(
        self, rows: Sequence[int], columns: Sequence[int], extent: CellRange,
        heights: Mapping[int, Decimal | UNDETERMINED],
    ) -> DrawableStyle:
        """Return the frame of a range among a table's rows and columns, and its edges.

        A table not yet placed gives the range its size alone.
        """
        start, end = extent.start, extent.end
        assert start is not None and end is not None
        before = self.styleFind(
            rows[:start.row - 1], columns[:start.col - 1], heights
        )
        size = self.styleFind(
            rows[start.row - 1:end.row], columns[start.col - 1:end.col], heights
        )
        assert isinstance(before.width, Decimal)
        if before.left is None or before.top is None:
            return DrawableStyle(width=size.width, height=size.height)
        known = isinstance(before.height, Decimal)
        frame = DrawableStyle(
            left=before.left + before.width,
            top=before.top + before.height if isinstance(before.height, Decimal)
            else before.top,
            width=size.width, height=size.height,
        )
        position: dict[str, Any] = findPosition(frame)
        if not known:
            frame = replace(frame, top=None)
            position |= dict.fromkeys(
                ("topEdge", "centerY", "bottomEdge"), UNDETERMINED
            )
        return replace(frame, **position)


def findTrackSizes(
    sizes: Mapping[int, Decimal], default: Decimal, tracks: Sequence[int],
    total: Decimal,
) -> dict[int, Decimal]:
    """Return every size once the rows or columns given scale to a total, as in Numbers.

    Each scales on its own and stops at `minTrackSize`, so they can sum to more than
    the total (findings-07-drawables.md).
    """
    current = sum((sizes.get(track, default) for track in tracks), Decimal(0))
    return {**sizes} | {
        track: findStoredNumber(
            max(minTrackSize, sizes.get(track, default) * total / current)
        )
        for track in tracks
    }


def applyTableSize(
    placement: TablePlacement, rows: Sequence[int], columns: Sequence[int],
    drawableStyle: DrawableStyle, heights: Mapping[int, Decimal | UNDETERMINED],
) -> TablePlacement:
    """Return a placement whose visible tracks take any new width and height.

    A row whose drawn height is unknown weighs as much as the table's default, so the
    table takes the height given on any machine.
    """
    current = placement.styleFind(rows, columns, heights)
    sized = placement
    if drawableStyle.width is not None and drawableStyle.width != current.width:
        assert isinstance(drawableStyle.width, Decimal)
        sized = replace(sized, columnWidths=findTrackSizes(
            sized.columnWidths, sized.defaultColumnWidth,
            [each for each in columns if each not in sized.hiddenColumns],
            drawableStyle.width,
        ))
    if isinstance(drawableStyle.height, Decimal) and (
        drawableStyle.height != current.height
    ):
        drawn = {
            identity: height for identity, height in heights.items()
            if height is not UNDETERMINED
        }
        sized = replace(sized, rowHeights=findTrackSizes(
            {**drawn, **sized.rowHeights}, sized.defaultRowHeight,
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
    from pybers.table.dimensions import findCellMargins, findRowHeights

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
    extent = found if merge is None else merge.extent
    frame = replace(table._placement, drawableStyle=placed).rangeStyleComputed(
        table._rowIdentities, table._columnIdentities,
        extent, findRowHeights(table),
    )
    if found.start != found.end:
        return frame
    # One cell, or one merge, holds text, within its insets and half of each line.
    assert extent.end is not None
    across, down = findCellMargins(
        table, CellAddress(found.start.row, found.start.col),
        CellAddress(extent.end.row, extent.end.col),
    )
    return replace(
        frame, contentWidth=max(frame.width - across, Decimal(0))
        if isinstance(frame.width, Decimal) else UNDETERMINED,
        contentHeight=max(frame.height - down, Decimal(0))
        if isinstance(frame.height, Decimal) else UNDETERMINED,
    )


__all__ = [
    "TablePlacement", "applyTableSize", "findRangeStyle", "findTrackSizes",
    "resetColumnWidth", "resetRowHeight",
]
