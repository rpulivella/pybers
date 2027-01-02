# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Tables: the grid a caller holds, and the tiles and records it is stored as.

One feature, whole. `cells` is what a caller reaches through, and `_read` and
`_write` are the archive halves, private because a caller wanting a cell asks the
table for one rather than walking a tile.

**The cell store belongs to this feature, not to the caller.** `Table._cells` is
written by the table, `copy`, `relocation` and `structure`, and a caller reads
`Table.cells`, a read-only view of it.

**A table is sparse and declares more than it holds.** The grid comes from what the
table declares, never from which cells hold something: 7 of the 74 tables in the
documents declare more rows or columns than their records reach, so an inferred size
is silently short.

**A merge discards what it covers, and unmerging does not bring it back.** That is
measured rather than chosen, and it is why a covered position has no record and
`Table.cell` rejects one by name.
"""

from pybers.table.borders import (
    CellBorder,
    CellBorderPosition,
    CellBorders,
    CellBorderSide,
    CellBorderStyle,
)
from pybers.table.bordersdraw import formatCellBorders
from pybers.table.cell import Cell
from pybers.table.cells import Table
from pybers.table.changes import CellChange, CellChanges
from pybers.table.comparisons import (
    CellComparison,
    DateTimeComparison,
    DurationComparison,
    NumberComparison,
    TableFilterDateUnit,
    TableFilterRankUnit,
    TextComparison,
)
from pybers.table.fill import CellValueFill
from pybers.table.filterrules import (
    TableFilterRule,
    TableFilterRuleCell,
    TableFilterRuleDateTime,
    TableFilterRuleDuration,
    TableFilterRuleKind,
    TableFilterRuleNumber,
    TableFilterRuleText,
    TableFilterRuleUnknown,
)
from pybers.table.filters import (
    TableFilter,
    TableFilterColumn,
    TableFilterMatch,
)
from pybers.table.filtertext import formatTableFilter
from pybers.table.headers import TableHeaders
from pybers.table.inference import formatCellValue, parseCellValue
from pybers.table.kinds import CellKind, CellPresentation
from pybers.table.merges import MergeRange
from pybers.table.order import (
    CellOrder,
    CellOrderBoolean,
    CellOrderDateTime,
    CellOrderDuration,
    CellOrderEmpty,
    CellOrderError,
    CellOrderKind,
    CellOrderNumber,
    CellOrderText,
)
from pybers.table.rows import TableRow, TableRows
from pybers.table.tablestyle import (
    TableBand,
    TableLine,
    TableStyle,
    TableStyleChange,
    TableStyleError,
)
from pybers.table.tablestyletext import formatTableStyle, parseTableStyle
from pybers.table.trackchanges import TrackChange, TrackChanges
from pybers.table.tracks import (
    TrackStyle,
    TrackStyleError,
    TrackVisibility,
    formatTrackStyle,
    parseTrackStyle,
)
from pybers.table.values import CellValue

__all__ = [
    "CellOrder",
    "CellOrderBoolean",
    "CellOrderDateTime",
    "CellOrderDuration",
    "CellOrderEmpty",
    "CellOrderError",
    "CellOrderKind",
    "CellOrderNumber",
    "CellOrderText",
    "CellComparison",
    "DateTimeComparison",
    "DurationComparison",
    "NumberComparison",
    "TableFilter",
    "TableFilterColumn",
    "TableFilterDateUnit",
    "TableFilterMatch",
    "TableFilterRankUnit",
    "TableFilterRule",
    "TableFilterRuleCell",
    "TableFilterRuleDateTime",
    "TableFilterRuleDuration",
    "TableFilterRuleKind",
    "TableFilterRuleNumber",
    "TableFilterRuleText",
    "TableFilterRuleUnknown",
    "TextComparison",
    "Cell",
    "CellBorder",
    "CellBorderPosition",
    "CellBorderSide",
    "CellBorderStyle",
    "CellBorders",
    "CellPresentation",
    "CellKind",
    "CellChange",
    "CellChanges",
    "CellValue",
    "CellValueFill",
    "MergeRange",
    "Table",
    "TableHeaders",
    "TableBand",
    "TableLine",
    "TableStyle",
    "TableStyleChange",
    "TableStyleError",
    "TrackChange",
    "TrackChanges",
    "TrackStyle",
    "TrackStyleError",
    "TrackVisibility",
    "TableRow",
    "TableRows",
    "formatCellBorders",
    "formatCellValue",
    "formatTableFilter",
    "formatTableStyle",
    "formatTrackStyle",
    "parseCellValue",
    "parseTableStyle",
    "parseTrackStyle",
]
