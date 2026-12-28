# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Rows and columns added to and removed from a table, with every reference to them.

One edit moves four things together: the cells past the edit, the merges, every
formula in the document that reaches into the table, and the identity each track
carries. Everything is computed before anything is assigned, so a rejected edit
leaves the table and the document exactly as they were.

**A track keeps its identity wherever it moves**, which is how a row hidden before
an edit is still hidden after it: Numbers keys hidden state by that identity, not
by position. An added track gets a fresh one. Measured 2026-09-18 across
`56-structure-base` and all six of its edited copies.

**A merge grows when an insertion lands inside it** and does not copy into the new
track, measured in `56f-row-inserted-in-merge`. Numbers widens a selection until it
covers whole merges, so an edit made from a selected row never cuts one: only a
single selected cell does, which is what `56f` and `56g` were made from.

**A merged value outlives the track its anchor sat on**, and a merge left one cell
is unmerged rather than kept, both measured in `57-anchors-*` and `57-collapse-*`.
"""

import uuid
from dataclasses import replace
from typing import TYPE_CHECKING

from pybers.addressing.ranges import CellRange
from pybers.addressing.reference import (
    CellAddress,
    lastColumn,
    lastRow,
    toColumnNumber,
)
from pybers.addressing.text import ReferenceError
from pybers.addressing.tracks import GridEdit
from pybers.errors import composeFault, composeRejection, nothingWritten
from pybers.formula.nodes import Formula
from pybers.formula.restructure import FormulaRestructure, mapFormula
from pybers.table.headers import mapHeaders, validateHeaderCounts
from pybers.table.merges import MergeRange
from pybers.table.protection import validateUnprotected

if TYPE_CHECKING:
    from pybers.table.cell import Cell
    from pybers.table.cells import Table


def buildTrackIdentities(count: int) -> list[int]:
    """Return fresh identities for new rows or columns, as Numbers gives each one."""
    return [uuid.uuid4().int for _ in range(count)]


def toTrackNumber(track: int | str, rows: bool) -> int:
    """Return a row number, or a column number from a number or a letter label."""
    if not rows and isinstance(track, str):
        return toColumnNumber(track)
    if isinstance(track, int) and not isinstance(track, bool):
        return track
    axis = "row" if rows else "column"
    raise ReferenceError(composeRejection(
        f"The {axis} {track!r}", f"is not a {axis} number", notDone=nothingWritten
    ))


def buildGridEdit(
    table: Table, track: int | str, count: int, *, rows: bool, removing: bool
) -> GridEdit:
    """Return the edit a caller asked for, rejecting one the table cannot take.

    Added tracks may go anywhere from the first track to just past the last. Removed
    tracks must all exist, and at least one track must remain, since Numbers keeps
    no table without one.
    """
    at = toTrackNumber(track, rows)
    axis = "rows" if rows else "columns"
    held = table.rowCount if rows else table.colCount
    limit = lastRow if rows else lastColumn
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise ReferenceError(composeRejection(
            f"A count of {count!r} {axis}", "is not a whole number 1 or more",
            notDone=nothingWritten,
        ))
    if removing:
        if at < 1 or at + count - 1 > held:
            raise ReferenceError(composeRejection(
                str(table.reference),
                f"has only {held} {axis}. {count} starting at {at} cannot be removed",
                notDone=nothingWritten,
            ))
        if count >= held:
            raise ReferenceError(composeRejection(
                f"Removing {count} of the {held} {axis} in {table.reference}",
                "would leave none. A table requires at least one",
                notDone=nothingWritten,
            ))
    else:
        if not 1 <= at <= held + 1:
            raise ReferenceError(composeRejection(
                str(table.reference),
                f"has {held} {axis}. New ones cannot be added at {at}",
                f"Specify a position from 1 to {held + 1}",
                nothingWritten,
            ))
        if held + count > limit:
            raise ReferenceError(composeRejection(
                str(table.reference),
                f"would have {held + count} {axis}. Numbers allows at most {limit}",
                notDone=nothingWritten,
            ))
    validateUnprotected(
        table, f"{axis} cannot be {'removed' if removing else 'added'}"
    )
    edit = GridEdit(rows=rows, at=at, count=count, removing=removing)
    after = held - count if removing else held + count
    named = axis[:-1] if count == 1 else axis
    validateHeaderCounts(
        mapHeaders(table.headers, edit, held),
        after if rows else table.rowCount,
        table.colCount if rows else after,
        f"{'Removing' if removing else 'Adding'} {count} {named} at {at} "
        f"{'from' if removing else 'to'} {table.name!r}",
    )
    return edit


def mapCell(reference: CellAddress, edit: GridEdit) -> CellAddress | None:
    """Return where a cell lands, or None when the edit removes its track."""
    if edit.rows:
        row = edit.trackMap(reference.row)
        return None if row is None else CellAddress(row, reference.col)
    col = edit.trackMap(reference.col)
    return None if col is None else CellAddress(reference.row, col)


def mapMerge(merge: MergeRange, edit: GridEdit) -> MergeRange | None:
    """Return where a merge lands, or None when it stops being a merge.

    **A merge left one cell is unmerged, and keeps its value**, measured
    2026-09-21 in `57-collapse-row-deleted`, and one losing every track it
    covered is unmerged as well.
    """
    from pybers.table.merges import MergeRange

    startRow, startCol, endRow, endCol = merge.bounds
    begin, end = (startRow, endRow) if edit.rows else (startCol, endCol)
    mapped = edit.spanMap(begin, end)
    if mapped is None:
        return None
    if edit.rows:
        extent = CellRange(mapped[0], startCol, mapped[1], endCol)
    else:
        extent = CellRange(startRow, mapped[0], endRow, mapped[1])
    if extent.start == extent.end:
        return None
    return MergeRange(extent)


def findMergeAnchorMoves(
    table: Table, edit: GridEdit
) -> dict[CellAddress, CellAddress]:
    """Return where each merge whose anchor track goes carries its value.

    **The merged value survives its anchor's track**, measured 2026-09-21 in
    `57-anchors-anchor-row-deleted`, where deleting the row the anchor sat on left
    the merge one row shorter, still holding its text at the top of what remained.
    """
    moves: dict[CellAddress, CellAddress] = {}
    if not edit.removing:
        return moves
    for merge in table.mergeRanges:
        startRow, startCol, endRow, endCol = merge.bounds
        begin, end = (startRow, endRow) if edit.rows else (startCol, endCol)
        if not edit.at <= begin <= edit.last:
            continue
        mapped = edit.spanMap(begin, end)
        if mapped is None:
            continue
        anchor = (
            CellAddress(mapped[0], startCol) if edit.rows
            else CellAddress(startRow, mapped[0])
        )
        moves[merge.anchor] = anchor
    return moves


def countBrokenReferences(formula: Formula | None) -> int:
    """Return how many references in a formula point nowhere."""
    if formula is None:
        return 0
    return sum(1 for reference in formula.references if reference.broken)


def updateGrid(table: Table, edit: GridEdit) -> list[Cell]:
    """Apply one structural edit, and return each cell it left newly broken.

    The document's other tables are rewritten too, since a formula there can
    reach into this one by identity.
    """
    rowIdentities = list(table._rowIdentities)
    columnIdentities = list(table._columnIdentities)
    held = table.rowCount if edit.rows else table.colCount
    identities = rowIdentities if edit.rows else columnIdentities
    if len(identities) != held:
        raise ReferenceError(composeFault(
            str(table.reference), f"declares {held} "
            f"{'rows' if edit.rows else 'columns'} and identifies {len(identities)}, "
            "so which track is which cannot be told", nothingWritten,
        ))

    merges: list[MergeRange] = []
    for merge in table.mergeRanges:
        mergeMoved = mapMerge(merge, edit)
        if mergeMoved is not None:
            merges.append(mergeMoved)

    tables = (
        [table] if table.document is None
        else [*sheet.tables for sheet in table.document.sheets]
    )
    formulas: dict[int, Formula] = {}
    conditions: dict[int, tuple[Formula, ...]] = {}
    broken: list[Cell] = []
    for host in tables:
        rows, columns = edit.axisMapsSplit()
        change = FormulaRestructure(
            rows=rows,
            columns=columns,
            hostEdited=host is table,
            hostIdentity=host.identifier,
            targetTable=table.identifier,
            rowIdentities=rowIdentities,
            columnIdentities=columnIdentities,
        )
        for reference, cell in host.cells.items():
            if host is table and mapCell(reference, edit) is None:
                continue
            if host is table and cell._conditions:
                conditions[id(cell)] = tuple(
                    mapFormula(condition, reference, change)
                    for condition in cell._conditions
                )
            if cell.formula is None:
                continue
            rewritten = mapFormula(cell.formula, reference, change)
            if rewritten is cell.formula:
                continue
            formulas[id(cell)] = rewritten
            if countBrokenReferences(rewritten) > countBrokenReferences(cell.formula):
                broken.append(cell)

    carried = findMergeAnchorMoves(table, edit)
    cells: dict[CellAddress, Cell] = {}
    for reference, cell in table.cells.items():
        moved = carried.get(reference) or mapCell(reference, edit)
        if moved is not None:
            cells[moved] = cell

    for host in tables:
        for cell in host.cells.values():
            if id(cell) in formulas:
                cell.formula = formulas[id(cell)]
            if id(cell) in conditions:
                cell._conditions = conditions[id(cell)]
    for reference, cell in cells.items():
        cell.address = reference
    table._cells = cells
    table.mergeRanges = merges
    table._headers = mapHeaders(table._headers, edit, held)
    start = edit.at - 1
    crossing = columnIdentities if edit.rows else rowIdentities
    if edit.removing:
        table._borders.linesRemove(edit.rows, identities[start:start + edit.count])
        del identities[start:start + edit.count]
    else:
        added = buildTrackIdentities(edit.count)
        table._borders.linesAdd(
            edit.rows, added,
            previous=identities[start - 1] if start > 0 else None,
            displaced=identities[start] if start < len(identities) else None,
            crossing=crossing,
        )
        identities[start:start] = added
    if edit.rows:
        table._rowIdentities = identities
        table.rowCount = len(identities)
    else:
        table._columnIdentities = identities
        table.colCount = len(identities)
    if not edit.removing:
        addInheritedConditions(table, edit)
    return broken


def addInheritedConditions(table: Table, edit: GridEdit) -> None:
    """Give each added cell the highlighting of the cell it displaced, as Numbers does.

    Measured in `57-conditions-row-inserted` and `57-conditions-column-inserted`.
    """
    displaced = edit.at + edit.count
    for address, cell in list(table.cells.items()):
        if not cell._conditions or displaced != (
            address.row if edit.rows else address.col
        ):
            continue
        for track in range(edit.at, displaced):
            added = table.cell(
                replace(address, row=track) if edit.rows
                else replace(address, col=track)
            )
            added._conditions = cell._conditions
