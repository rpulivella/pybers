# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Hiding and showing the rows and columns a selector matches.

Every match is judged before any changes, so a rejected call leaves each table as it
was. A person's own hiding is all an edit sets: a filter, a category and a pivot keep
hiding whatever they hide.
"""

from collections.abc import Iterator
from dataclasses import replace
from typing import TYPE_CHECKING

from pybers.addressing.ranges import CellRange
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.status import PartSkip
from pybers.table.cells import Table
from pybers.table.trackchanges import TrackChange, TrackChanges
from pybers.table.tracks import (
    TrackStyle,
    TrackVisibility,
    findTrackHiding,
    hidingOrder,
    listHiddenTracks,
)

if TYPE_CHECKING:
    from pybers.document.sheets import Document
    from pybers.selection.selector import SelectorLike

# What hides a track besides a person, and what a person changes in Numbers to show it.
hidingRemedies: frozendict[TrackVisibility, tuple[str, str]] = frozendict({
    TrackVisibility.FILTER: ("a filter", "Change the filter"),
    TrackVisibility.CATEGORY: ("a collapsed category", "Expand the category"),
    TrackVisibility.PIVOT: ("a pivot", "Change the pivot"),
})


def iterateTracks(extent: CellRange) -> Iterator[CellRange]:
    """Yield each whole row or column a range open on one axis covers."""
    if extent.startRow is not None and extent.endRow is not None:
        for row in range(extent.startRow, extent.endRow + 1):
            yield CellRange(row, None, row, None, table=extent.table)
    elif extent.startCol is not None and extent.endCol is not None:
        for column in range(extent.startCol, extent.endCol + 1):
            yield CellRange(None, column, None, column, table=extent.table)


def validateShowable(track: CellRange, hidden: tuple[TrackVisibility, ...]) -> None:
    """Reject showing a track no person hid, which only its other cause can show."""
    if not hidden or TrackVisibility.COLLAPSE in hidden:
        return
    cause, remedy = hidingRemedies[hidden[0]]
    raise WriteError(composeRejection(
        f"`{track}`", f"is hidden by {cause}", f"{remedy} in Numbers to show it",
        nothingWritten,
    ))


def validateBodyShown(table: Table, hiding: set[int], rows: bool) -> None:
    """Reject hiding the last visible row or column outside a table's headers.

    Numbers disables Hide Row and Hide Column there, whatever headers and footers
    would still show (findings-03-structure.md).
    """
    headers = table.headers
    first, last = (
        (headers.headerRows + 1, table.rowCount - headers.footerRows) if rows
        else (headers.headerColumns + 1, table.colCount)
    )
    body = set(range(first, last + 1))
    hidden = listHiddenTracks(table, rows).keys() | hiding
    if hiding & body and body <= hidden:
        noun = "row" if rows else "column"
        raise WriteError(composeRejection(
            f"`{table.reference}`", f"cannot have every body {noun} hidden",
            f"Leave at least one body {noun} visible", nothingWritten,
        ))


def updateTrackStyles(
    document: Document, selector: SelectorLike, trackStyle: TrackStyle
) -> TrackChanges:
    """Change what a style states on every whole row and column a selector matches."""
    from pybers.drawable.update import validateUnlocked
    from pybers.selection.matching import findPartKind, selectParts

    if not isinstance(trackStyle, TrackStyle):
        raise WriteError(composeRejection(
            f"A {type(trackStyle).__name__}", "is not a track style",
            "Provide a `TrackStyle`", nothingWritten,
        ))
    if trackStyle.visibility is None:
        raise WriteError(composeRejection(
            "The track style given", "states no property",
            "Provide a `visibility`", nothingWritten,
        ))
    trackStyle.validate()
    collapsing = trackStyle.visibility is TrackVisibility.COLLAPSE
    skipped: list[PartSkip] = []
    changes: dict[CellRange, TrackChange] = {}
    hiding: dict[tuple[int, bool], tuple[Table, set[int]]] = {}
    for part in selectParts(document, selector):
        table, extent = part.table, part.reference
        if table is None or not isinstance(extent, CellRange) or not (
            extent.rowsUnbounded or extent.colsUnbounded
        ):
            skipped.append(PartSkip(
                str(extent), f"is a {findPartKind(part)}, not a whole row or column"
            ))
            continue
        for track in iterateTracks(extent):
            hidden = findTrackHiding(table, replace(track, table=None))
            if not collapsing:
                validateShowable(track, hidden)
            before = table.trackStyleFind(replace(track, table=None))
            changes[track] = TrackChange(track, before, trackStyle)
            if before == trackStyle:
                continue
            validateUnlocked(str(table.reference), table, ())
            number = track.startRow or track.startCol
            assert number is not None
            _, numbers = hiding.setdefault(
                (id(table), track.startRow is not None), (table, set())
            )
            numbers.add(number)
    if collapsing:
        for (_, rows), (table, numbers) in hiding.items():
            validateBodyShown(table, numbers, rows)
    for (_, rows), (table, numbers) in hiding.items():
        applyVisibility(table, numbers, rows, collapsing)
    return TrackChanges(tuple(changes.values()), tuple(skipped))


def applyVisibility(
    table: Table, numbers: set[int], rows: bool, collapsing: bool
) -> None:
    """Record that a person hides or shows each row or column, by its number."""
    placement = table._placement
    held, identities = (
        (placement.hiddenRows, table._rowIdentities) if rows
        else (placement.hiddenColumns, table._columnIdentities)
    )
    for number in numbers:
        identity = identities[number - 1]
        stated = {*held.get(identity, ())} - {TrackVisibility.COLLAPSE}
        if collapsing:
            stated.add(TrackVisibility.COLLAPSE)
        if stated:
            held[identity] = tuple(each for each in hidingOrder if each in stated)
        else:
            held.pop(identity, None)


__all__ = ["updateTrackStyles"]
