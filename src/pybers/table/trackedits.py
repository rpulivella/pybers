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
    findBodyHiddenRejection,
    findTrackHiding,
    setTrackStyle,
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
    setting: list[tuple[Table, CellRange]] = []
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
            setting.append((table, replace(track, table=None)))
    if collapsing:
        for (_, rows), (table, numbers) in hiding.items():
            rejection = findBodyHiddenRejection(table, rows, numbers)
            if rejection is not None:
                raise WriteError(rejection)
    for table, track in setting:
        setTrackStyle(table, track, trackStyle)
    return TrackChanges(tuple(changes.values()), tuple(skipped))


__all__ = ["updateTrackStyles"]
