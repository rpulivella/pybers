# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The size a cell needs, and the height each row takes from its cells.

How `Cell` and `Table` compute their own dimensions. A cell asks what it holds and adds
its insets, and a row takes its neediest visible cell and half of the lines around it
(findings-03-structure.md).
"""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

from pybers.absence import UNDETERMINED
from pybers.addressing.reference import CellAddress
from pybers.color.colors import findStoredNumber
from pybers.dimensions import Dimensions, DimensionsContext
from pybers.drawable.drawables import readStatedDimensions
from pybers.richtext.edits import buildPlainRichText
from pybers.style.cells import CellStyleTextWrap, findInsets
from pybers.style.merging import updateStyles
from pybers.style.strokes import Stroke
from pybers.table.borders import CellBorderSide
from pybers.table.cell import Cell
from pybers.table.kinds import CellKind

if TYPE_CHECKING:
    from pybers.table.cells import Table


def measureCell(cell: Cell, context: DimensionsContext) -> Dimensions:
    """Return the size a cell needs, its insets included and no border.

    Only text wraps, so any other value takes one line however wide it shows.
    """
    assert cell.table is not None and context.paragraphStyle is not None
    inherited = cell.table._cellStyleInheritedFind(cell.address)
    box = inherited if cell.cellStyle is None else updateStyles(
        cell.cellStyle, inherited
    )
    across, down = findInsets(box)
    wraps = box.textWrap is not CellStyleTextWrap.NOWRAP
    within = replace(
        context, width=context.width - across
        if wraps and context.width is not None else None,
    )
    control = cell.presentation.control
    if control is not None:
        needed = control.dimensionsComputed(within)
    elif isinstance(cell.value, str):
        richText = cell.richText or buildPlainRichText(
            cell.value, context.paragraphStyle
        )
        needed = richText.dimensionsComputed(within)
    elif cell.kind is CellKind.UNKNOWN:
        needed = Dimensions(UNDETERMINED, UNDETERMINED)
    else:
        # Imported here, as reading a font loads fontTools.
        from pybers.richtext.dimensions import measureLine

        # pybers does not write a value as its format shows it.
        needed = replace(measureLine(within), width=UNDETERMINED)
    # A highlighting rule may embolden text, which moves where it wraps.
    if cell._conditions and within.width is not None:
        needed = Dimensions(UNDETERMINED, UNDETERMINED)
    return Dimensions(
        needed.width if needed.width is UNDETERMINED else needed.width + across,
        needed.height if needed.height is UNDETERMINED else needed.height + down,
    )


def measureTable(table: Table) -> Dimensions:
    """Return the size of a table's visible rows and columns as drawn."""
    return readStatedDimensions(table._placement.styleFind(
        table._rowIdentities, table._columnIdentities, findRowHeights(table)
    ))


def findRowHeights(
    table: Table, only: int | None = None
) -> dict[int, Decimal | UNDETERMINED]:
    """Return the height Numbers draws each visible row at, by its identity.

    `only` is the number of one row to measure, with any its merges reach up to.

    A row stating none takes what its neediest visible cell needs, plus half of the
    thickest line above and half of the thickest below. A merge across columns has
    their widths, and one down rows gives its last what it still needs
    (findings-03-structure.md). Outside a document no text has a style, so none is
    known.
    """
    placement = table._placement
    rows = set() if only is None else findRowsNeeded(table, only)
    heights: dict[int, Decimal | UNDETERMINED] = {
        identity: placement.rowHeights.get(identity, UNDETERMINED)
        for row, identity in enumerate(table._rowIdentities, start=1)
        if identity not in placement.hiddenRows and (only is None or row in rows)
    }
    if table.document is None or UNDETERMINED not in heights.values():
        return heights
    merges = {merge.anchor: merge.bounds for merge in table.mergeRanges}
    covered = {
        each for merge in table.mergeRanges for each in merge.extent
    } - merges.keys()
    # Cells alike in all that sizes them are measured once.
    measured: dict[object, Decimal | UNDETERMINED] = {}
    owed: dict[int, list[tuple[int, Decimal | UNDETERMINED]]] = {}
    for row, rowIdentity in enumerate(table._rowIdentities, start=1):
        if rowIdentity not in heights:
            continue
        stated = heights[rowIdentity]
        needs = [
            findRemainder(need, [
                heights[each] for each in table._rowIdentities[first - 1:row - 1]
                if each in heights
            ]) for first, need in owed.get(row, ())
        ]
        for column, columnIdentity in enumerate(table._columnIdentities, start=1):
            where = CellAddress(row, column)
            if columnIdentity in placement.hiddenColumns or where in covered:
                continue
            last, right = row, column
            if where in merges:
                _, _, last, right = merges[where]
            if stated is not UNDETERMINED and last == row:
                continue
            need = findCellHeight(table, where, right, measured)
            if last == row:
                needs.append(need)
            else:
                owed.setdefault(last, []).append((row, need))
        if stated is UNDETERMINED and UNDETERMINED not in needs:
            known = [each for each in needs if each is not UNDETERMINED]
            heights[rowIdentity] = findStoredNumber(
                max(known, default=Decimal(0)) + findLineHalves(table, row)
            )
    return heights


def findRowsNeeded(table: Table, row: int) -> set[int]:
    """Return the rows one row's height follows from: it, and any a merge ties to it."""
    rows = {row}
    # From the lowest merge up, so one ending in a row just added is still ahead.
    for merge in sorted(table.mergeRanges, key=lambda each: -each.bounds[2]):
        first, _, last, _ = merge.bounds
        if last in rows:
            rows |= {*range(first, last + 1)}
    return rows


def findRemainder(
    need: Decimal | UNDETERMINED, above: Sequence[Decimal | UNDETERMINED]
) -> Decimal | UNDETERMINED:
    """Return what a merge still needs below the rows above, unknown where one is."""
    known = [each for each in above if each is not UNDETERMINED]
    if need is UNDETERMINED or len(known) < len(above):
        return UNDETERMINED
    return need - sum(known, Decimal(0))


def findCellHeight(
    table: Table, where: CellAddress, right: int,
    measured: dict[object, Decimal | UNDETERMINED],
) -> Decimal | UNDETERMINED:
    """Return the height a cell reaching a column needs, from `measured` if held."""
    assert table.document is not None
    cell = table.cells.get(where) or Cell(where, table=table)
    applied = cell.paragraphStyle or table.cellParagraphStyleInheritedFind(where)
    held = {each.name for each in table.document.styles.paragraphStyles}
    if cell.richText is None and applied.name not in held:
        # A document Numbers made gains the reset's own style as a table is saved.
        return UNDETERMINED
    width = table._placement.widthFind(
        table._columnIdentities[where.col - 1:right]
    ) - (
        findLineWidth(table, where, CellBorderSide.LEFT)
        + findLineWidth(table, CellAddress(where.row, right), CellBorderSide.RIGHT)
    ) / 2
    key = (
        applied, cell.cellStyle, table._cellStyleInheritedFind(where), width,
        cell.value if isinstance(cell.value, str) else None, cell.richText,
        cell.kind, cell.presentation.control, bool(cell._conditions),
    )
    if key not in measured:
        measured[key] = cell.dimensionsComputed(
            DimensionsContext(table.document.styles, width, applied)
        ).height
    return measured[key]


def findCellMargins(
    table: Table, start: CellAddress, end: CellAddress
) -> tuple[Decimal, Decimal]:
    """Return what a cell's insets and half of its lines take, across and down.

    A merge reaches from `start` to `end`, and any other cell is both.
    """
    across, down = findInsets(table.cellStyleComputed(start))
    left, right, top, bottom = (
        findLineWidth(table, where, side) / 2 for where, side in (
            (start, CellBorderSide.LEFT), (end, CellBorderSide.RIGHT),
            (start, CellBorderSide.TOP), (end, CellBorderSide.BOTTOM),
        )
    )
    return across + left + right, down + top + bottom


def findLineHalves(table: Table, row: int) -> Decimal:
    """Return half the thickest line above a row and half the thickest below it."""
    shown = [
        CellAddress(row, column)
        for column, identity in enumerate(table._columnIdentities, start=1)
        if identity not in table._placement.hiddenColumns
    ]
    return sum((
        max((findLineWidth(table, each, side) for each in shown), default=Decimal(0))
        for side in (CellBorderSide.TOP, CellBorderSide.BOTTOM)
    ), Decimal(0)) / 2


def findLineWidth(table: Table, where: CellAddress, side: CellBorderSide) -> Decimal:
    """Return the width of the line a cell draws on one side, 0 for none."""
    line = table.cellBorderComputed(where, side)
    return line.width if isinstance(line, Stroke) else Decimal(0)


__all__ = ["findCellMargins", "findRowHeights", "measureCell", "measureTable"]
