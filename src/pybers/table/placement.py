# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Where a table sits on its sheet, and each of its rows' heights and columns' widths.

A size is keyed by its line's identity rather than its position, so a structural edit
carries every size with its line, and a line with no size takes the table's default,
as a header storing 0 does. A table's width and height are its lines' sums, since
Numbers keeps the frame it stores stale (findings-07-drawables.md).
"""

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from decimal import Decimal

from pybers.drawable.drawables import DrawableStyle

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

    def drawableStyleComputed(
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


__all__ = ["TablePlacement", "resetColumnWidth", "resetRowHeight"]
