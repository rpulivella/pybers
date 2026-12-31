# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Hiding, showing and sizing the rows and columns a selector matches.

Every match is judged before any changes, so a rejected call leaves each table as it
was. An edit sets only a person's own hiding: a filter, a category and a pivot keep
hiding whatever they hide. A size below the narrowest Numbers draws becomes it, as one
typed in Numbers' inspector does.
"""

from collections.abc import Iterator
from dataclasses import fields, replace
from decimal import Decimal
from typing import TYPE_CHECKING

from pybers.addressing.ranges import CellRange
from pybers.color.colors import findStoredNumber
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.status import PartSkip
from pybers.table.cells import Table
from pybers.table.trackchanges import TrackChange, TrackChanges
from pybers.table.tracks import (
    TrackStyle,
    TrackVisibility,
    findBodyHiddenRejection,
    findTrackHiding,
    hidingCauses,
    minTrackSize,
    setTrackStyle,
)

if TYPE_CHECKING:
    from pybers.document.sheets import Document
    from pybers.selection.selector import SelectorLike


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
    cause, remedy = hidingCauses[hidden[0]]
    raise WriteError(composeRejection(
        f"`{track}`", f"is hidden by {cause}", f"{remedy} in Numbers to show it",
        nothingWritten,
    ))


def findSettableStyle(trackStyle: TrackStyle, isRow: bool) -> TrackStyle:
    """Return what a style states that a row, or a column, takes, each size settable."""
    name = "height" if isRow else "width"
    size = getattr(trackStyle, name)
    if isinstance(size, Decimal):
        size = max(minTrackSize, findStoredNumber(size))
    return TrackStyle(trackStyle.visibility, **{name: size})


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
    if trackStyle == TrackStyle():
        raise WriteError(composeRejection(
            "The track style given", "states no property",
            "Provide a `visibility`, a `height` or a `width`", nothingWritten,
        ))
    trackStyle.validate()
    collapsing = trackStyle.visibility is TrackVisibility.COLLAPSE
    skipped: list[PartSkip] = []
    changes: dict[CellRange, TrackChange] = {}
    hiding: dict[tuple[int, bool], tuple[Table, set[int]]] = {}
    setting: list[tuple[Table, CellRange, TrackStyle]] = []
    for part in selectParts(document, selector):
        table, extent = part.table, part.reference
        if table is None or not isinstance(extent, CellRange) or not (
            extent.rowsUnbounded or extent.colsUnbounded
        ):
            skipped.append(PartSkip(
                str(extent), f"is a {findPartKind(part)}, not a whole row or column"
            ))
            continue
        settable = findSettableStyle(trackStyle, extent.startRow is not None)
        if settable == TrackStyle():
            skipped.append(PartSkip(
                str(extent), "offers no "
                + ("width" if extent.startRow is not None else "height")
            ))
            continue
        for track in iterateTracks(extent):
            if trackStyle.visibility is TrackVisibility.VISIBLE:
                validateShowable(
                    track, findTrackHiding(table, replace(track, table=None))
                )
            before = table.trackStyleFind(replace(track, table=None))
            after = replace(before, **{
                each.name: getattr(settable, each.name) for each in fields(settable)
                if getattr(settable, each.name) is not None
            })
            changes[track] = TrackChange(track, before, after)
            if before == after:
                continue
            validateUnlocked(str(table.reference), table, ())
            setting.append((table, replace(track, table=None), settable))
            if before.visibility == after.visibility:
                continue
            number = track.startRow or track.startCol
            assert number is not None
            _, numbers = hiding.setdefault(
                (id(table), track.startRow is not None), (table, set())
            )
            numbers.add(number)
    if collapsing:
        for (_, rows), (table, numbers) in hiding.items():
            rejection = findBodyHiddenRejection(table, rows, numbers)
            if rejection is not None:
                raise WriteError(rejection)
    for table, track, settable in setting:
        setTrackStyle(table, track, settable)
    return TrackChanges(tuple(changes.values()), tuple(skipped))


__all__ = ["updateTrackStyles"]
