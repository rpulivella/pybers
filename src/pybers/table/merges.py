# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A rectangular block of cells merged into one, anchored at its top-left cell.

The model half of a merge. How one is stored, as a formula in the merge store,
is `_merges`, and what it discards is `Table.mergeAdd`'s to say.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pybers.addressing.ranges import CellRange
from pybers.addressing.reference import (
    CellAddress,
    CellReferenceLike,
)
from pybers.addressing.text import ReferenceError
from pybers.errors import composeRejection, nothingWritten

if TYPE_CHECKING:
    from pybers.table.cells import Table


@dataclass(frozen=True, slots=True)
class MergeRange:
    """A rectangular block of cells merged into one, anchored at its top-left cell.

    A `CellRange` rather than four numbers, so which cells a merge covers has one
    answer. A merge is always bounded, unlike a range, and that is checked.
    """

    extent: CellRange

    def __post_init__(self) -> None:
        """Reject an unbounded extent, and drop the locking markers of a bounded one."""
        extent = self.extent
        if extent.rowsUnbounded or extent.colsUnbounded:
            raise ReferenceError(composeRejection(
                str(extent),
                "is open on an axis",
                "Bound its rows and its columns",
            ))
        # A merge is a block of positions, and a position carries no lock.
        object.__setattr__(
            self,
            "extent",
            CellRange(extent.startRow, extent.startCol, extent.endRow, extent.endCol),
        )

    @property
    def corner(self) -> CellAddress:
        """Return the bottom-right cell, the anchor itself for a merge one cell wide."""
        end = self.extent.end
        return self.anchor if end is None else end.address

    @property
    def anchor(self) -> CellAddress:
        """Return the top-left cell, the one that holds the merge's value."""
        anchor = self.extent.start
        if anchor is None:
            raise ReferenceError(
                composeRejection(str(self.extent), "has no anchor cell")
            )
        return anchor.address

    @property
    def bounds(self) -> tuple[int, int, int, int]:
        """Return the block's corners as (startRow, startCol, endRow, endCol).

        `__post_init__` rejects an unbounded extent, so all four are present. Saying so
        in the return type spares every caller a re-check: a merge that cannot be
        unbounded should not look like one that can.
        """
        startRow, startCol = self.extent.startRow, self.extent.startCol
        endRow, endCol = self.extent.endRow, self.extent.endCol
        if startRow is None or startCol is None or endRow is None or endCol is None:
            raise ReferenceError(composeRejection(
                str(self.extent),
                "is open on an axis",
                "Bound its rows and its columns",
            ))
        return (startRow, startCol, endRow, endCol)

    def covers(self, address: CellReferenceLike) -> bool:
        """Report whether this merge occupies a cell, its anchor included."""
        return self.extent.covers(address)


def addMerge(table: Table, extent: CellRange) -> MergeRange:
    """Merge a bounded block of a table's cells, discarding every cell it covers."""
    # Numbers offers no merge of one cell, so none is written unconfirmed.
    if extent.start == extent.end:
        raise ReferenceError(composeRejection(
            str(extent), "is one cell. A merge requires at least two",
            notDone=nothingWritten,
        ))
    merge = MergeRange(extent)
    # Checked before anything is discarded, so a rejected merge changes nothing.
    for existing in table.mergeRanges:
        if any(existing.covers(reference) for reference in merge.extent):
            raise ReferenceError(composeRejection(
                str(merge.extent), f"overlaps the merge {existing.extent}",
                "Remove that merge first",
                nothingWritten,
            ))
    table.mergeRanges.append(merge)
    for reference in merge.extent:
        if reference != merge.anchor:
            table._cells.pop(reference, None)
    return merge


__all__ = ["MergeRange", "addMerge"]
