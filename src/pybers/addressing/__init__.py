# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
How a cell and a rectangle of cells are named, which every feature reaches for.

Public, and below the features rather than inside one: a formula refers to a cell, a
table is indexed by one, and a merge covers a rectangle of them, so addressing
belongs to none of the three and is used by all of them.

Split in two by what each has to represent. A single cell always has a row and a
column, and only a range has to express the absence of one, since a whole-column
reference is a column with no row at all.

Two things here return a valid-looking wrong answer rather than raising, which is
why each carries its own guard in the module that owns it:

- **Column labels are base-26 with no zero digit.** Z is 26 and AA is 27, so an
  ordinary base conversion is off by one at every 26 boundary and selects a real
  column, simply not the requested one.
- **The dollar sign is a per-axis fact.** One formula holds an absolute column
  beside a relative row and then the reverse, so a single flag per reference
  cannot represent what Numbers stores.
"""

from pybers.addressing.ranges import (
    AxisBound,
    CellRange,
    CellRangeLike,
    CellRangeList,
    RangeEndpoint,
    SelectionMatch,
    formatEndpoint,
    listSeparator,
    parseEndpoint,
    rangeSeparator,
    toCellRanges,
)
from pybers.addressing.reference import (
    CellAddress,
    CellOffset,
    CellReference,
    CellReferenceLike,
    DrawableReference,
    FontReference,
    NamedStyleKind,
    NamedStyleReference,
    SheetReference,
    TableReference,
    TextSliceReference,
    absoluteMarker,
    alphabetSize,
    cellPattern,
    chooseMarker,
    firstColumn,
    firstRow,
    toCellReference,
    toColumnLetter,
    toColumnNumber,
)
from pybers.addressing.text import (
    ReferenceError,
    escapeSelectorName,
    referenceSeparator,
)
from pybers.addressing.tracks import GridEdit, LinesUnchanged, TrackMapping

__all__ = [
    "AxisBound",
    "CellAddress",
    "CellOffset",
    "CellReferenceLike",
    "CellRange",
    "CellRangeList",
    "CellReference",
    "GridEdit",
    "TrackMapping",
    "LinesUnchanged",
    "CellRangeLike",
    "RangeEndpoint",
    "SelectionMatch",
    "ReferenceError",
    "escapeSelectorName",
    "referenceSeparator",
    "DrawableReference",
    "FontReference",
    "NamedStyleKind",
    "NamedStyleReference",
    "SheetReference",
    "TableReference",
    "TextSliceReference",
    "absoluteMarker",
    "alphabetSize",
    "cellPattern",
    "toColumnLetter",
    "toColumnNumber",
    "formatEndpoint",
    "firstColumn",
    "firstRow",
    "listSeparator",
    "chooseMarker",
    "parseEndpoint",
    "rangeSeparator",
    "toCellRanges",
    "toCellReference",
]
