# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A formula rewritten for rows or columns added to or removed from a table.

**A structural edit moves locked references too.** Locking pins a reference
against being dragged, not against the grid changing under it: inserting two rows
above row 2 turned `$A$1:$A$10` into `$A$1:$A$12` and `$A$8` into `$A$10`, measured
2026-09-18 in `56b-row-inserted`. Every reference is therefore resolved to real tracks,
those tracks are mapped, and the result is stored back in the form it came in.

**A range moves each end on its own**, which is what keeps `C3:C25` from losing
its first rows when a row goes in at 10. A reference whose tracks are all removed
becomes `#REF!` and records the tracks it lost, as Numbers does.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from pybers.addressing.reference import CellAddress
from pybers.addressing.tracks import TrackMapping
from pybers.errors import composeFault
from pybers.formula.nodes import (
    Coordinate,
    Formula,
    FormulaNode,
    FormulaRange,
    FormulaReference,
    FormulaReferenceLoss,
    Span,
    brokenReferenceNodeType,
    mapFormulaNodes,
)


@dataclass(frozen=True, slots=True)
class FormulaRestructure:
    """A structural change to one table, as a formula anywhere has to see it.

    `rows` and `columns` say where each track of the edited table lands, one edit
    or several combined. `hostEdited` says the formula lives in that table, and
    `targetTable` specifies it the way a reference does, so a local reference matches
    it only from inside. The identities are its tracks before the change, which is
    what a broken reference records.
    """

    rows: TrackMapping
    columns: TrackMapping
    hostEdited: bool
    hostIdentity: str
    targetTable: str
    rowIdentities: Sequence[int]
    columnIdentities: Sequence[int]

    def targets(self, tableId: str | None) -> bool:
        """Report whether a reference specifying this table reaches the edited one."""
        if tableId is None:
            return self.hostEdited
        return tableId == self.targetTable


def mapFormula(
    formula: Formula, host: CellAddress, change: FormulaRestructure
) -> Formula:
    """Return a formula whose references follow the edit, or the same one unchanged.

    `host` is where the formula sat before the edit.
    """
    return mapFormulaNodes(formula, lambda node: mapFormulaNode(node, host, change))


def mapFormulaNode(
    node: FormulaNode, host: CellAddress, change: FormulaRestructure
) -> FormulaNode:
    """Return one node following the edit, or the same node when nothing moves."""
    content = node.content
    if isinstance(content, FormulaReference) and not content.broken:
        moved: FormulaReference | FormulaRange | None = mapFormulaReference(
            content, host, change
        )
    elif isinstance(content, FormulaRange):
        moved = mapFormulaRange(content, host, change)
    else:
        return node
    if moved is content:
        return node
    if moved is None:
        return FormulaNode(
            brokenReferenceNodeType, findReferenceLoss(content, host, change)
        )
    # The bytes as read travel with it, so fields this model does not interpret
    # survive, the same as they survive a retarget.
    return FormulaNode(node.nodeType, moved, node.raw)


class TrackLost:
    """The marker for a track an edit removed, as against one it left in place."""


trackLost: TrackLost = TrackLost()


def mapHostTrack(track: int, tracks: TrackMapping, change: FormulaRestructure) -> int:
    """Return where the formula's own row or column lands."""
    if not change.hostEdited:
        return track
    moved = tracks.trackMap(track)
    if moved is None:
        raise RuntimeError(composeFault(
            f"Row or column {track}",
            "is removed, and a removed cell has no formula to move",
        ))
    return moved


def mapCoordinate(
    coordinate: Coordinate | None,
    hostTrack: int,
    tracks: TrackMapping,
    reaches: bool,
    change: FormulaRestructure,
) -> Coordinate | TrackLost | None:
    """Return one axis of a reference after the change, or `trackLost`.

    The axis is resolved to a real track, that track is mapped when the reference
    reaches the changed table, and the result is stored in the form it came in.
    """
    if coordinate is None:
        return None
    target = coordinate.resolve(hostTrack)
    if reaches:
        mapped = tracks.trackMap(target)
        if mapped is None:
            return trackLost
        target = mapped
    newHost = mapHostTrack(hostTrack, tracks, change)
    value = target if coordinate.absolute else target - newHost
    if value == coordinate.value:
        return coordinate
    return Coordinate(value, coordinate.absolute)


def mapFormulaReference(
    reference: FormulaReference, host: CellAddress, change: FormulaRestructure
) -> FormulaReference | None:
    """Return a single-cell reference after the change, None when its cell is gone."""
    reaches = change.targets(reference.tableId)
    column = mapCoordinate(reference.column, host.col, change.columns, reaches, change)
    row = mapCoordinate(reference.row, host.row, change.rows, reaches, change)
    if isinstance(column, TrackLost) or isinstance(row, TrackLost):
        return None
    if column is reference.column and row is reference.row:
        return reference
    return FormulaReference(column, row, reference.tableId)


def mapSpan(
    span: Span | None,
    hostTrack: int,
    tracks: TrackMapping,
    reaches: bool,
    change: FormulaRestructure,
) -> Span | TrackLost | None:
    """Return one axis of a range after the change, each end moving alone."""
    if span is None:
        return None
    begin, end = span.resolve(hostTrack)
    if reaches:
        mapped = tracks.spanMap(begin, end)
        if mapped is None:
            return trackLost
        begin, end = mapped
    shift = 0 if span.absolute else mapHostTrack(hostTrack, tracks, change)
    # A span of one track omits its end, as `56g` stores the range it shrank to one.
    moved = Span(begin - shift, None if begin == end else end - shift, span.absolute)
    return span if moved == span else moved


def mapFormulaRange(
    extent: FormulaRange, host: CellAddress, change: FormulaRestructure
) -> FormulaRange | None:
    """Return a range after the change, None when it loses every track."""
    reaches = change.targets(extent.tableId)
    columns = mapSpan(extent.columns, host.col, change.columns, reaches, change)
    rows = mapSpan(extent.rows, host.row, change.rows, reaches, change)
    if isinstance(columns, TrackLost) or isinstance(rows, TrackLost):
        return None
    if columns is extent.columns and rows is extent.rows:
        return extent
    return FormulaRange(columns, rows, extent.tableId)


def findReferenceLoss(
    content: FormulaReference | FormulaRange,
    host: CellAddress,
    change: FormulaRestructure,
) -> FormulaReference:
    """Return the broken reference a lost one becomes, specifying each track it covered.

    A broken range specifies its own table even from inside it, as `56c` wrote one. An
    axis the reference never specified breaks as locked, as a whole-column rule's row
    did in `59-conditions-relative-column-a-deleted`.
    """
    if isinstance(content, FormulaRange):
        rows = findTrackIdentities(content.rows, host.row, change.rowIdentities)
        columns = findTrackIdentities(
            content.columns, host.col, change.columnIdentities
        )
        loss = FormulaReferenceLoss(
            columns, rows, True,
            content.columns is None or content.columns.absolute,
            content.rows is None or content.rows.absolute,
        )
        tableId = content.tableId or change.hostIdentity
        return FormulaReference(tableId=tableId, broken=True, loss=loss)
    rows = findTrackIdentity(content.row, host.row, change.rowIdentities)
    columns = findTrackIdentity(content.column, host.col, change.columnIdentities)
    loss = FormulaReferenceLoss(
        columns, rows, False,
        content.column is None or content.column.absolute,
        content.row is None or content.row.absolute,
    )
    return FormulaReference(tableId=content.tableId, broken=True, loss=loss)


# The identity a broken reference records for an axis it never specified, as a
# whole-column highlighting rule recorded its row in
# `59-conditions-relative-column-a-deleted`.
unnamedTrackIdentity: int = 0


def findTrackIdentity(
    coordinate: Coordinate | None, hostTrack: int, identities: Sequence[int]
) -> tuple[int, ...]:
    """Return the identity of the track a coordinate selects, or zero when unbounded."""
    if coordinate is None:
        return (unnamedTrackIdentity,)
    return (identities[coordinate.resolve(hostTrack) - 1],)


def findTrackIdentities(
    span: Span | None, hostTrack: int, identities: Sequence[int]
) -> tuple[int, ...]:
    """Return the identities of every track a span covers, or none when unbounded."""
    if span is None:
        return ()
    begin, end = span.resolve(hostTrack)
    return tuple(identities[track - 1] for track in range(begin, end + 1))
