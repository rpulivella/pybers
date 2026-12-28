# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
How a table shows one of its rows or columns: whether it is visible, and what hides it.

A track is a whole row or a whole column, and its style states what a person set. What
shows is computed, since a filter, a collapsed category or a pivot hides a track that a
person left visible. Each is reached by the `CellRange` that selects it, `3` or `B`.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar

from pybers.addressing.ranges import CellRange, CellRangeLike, toCellRanges
from pybers.addressing.reference import firstColumn, firstRow
from pybers.addressing.text import ReferenceError
from pybers.errors import (
    Message,
    PybersError,
    WriteError,
    composeChoiceRejection,
    composeRejection,
    nothingWritten,
)
from pybers.validation import Validated, ValueRule, buildKindRule, buildNumberRule

if TYPE_CHECKING:
    from pybers.table.cells import Table


class TrackStyleError(PybersError, ValueError):
    """Text that states no track style."""


class TrackVisibility(StrEnum):
    """Whether a row or a column shows, and when it does not, what hides it.

    A person sets `visible` or `collapse`, CSS's keywords for a track. The others are
    computed, each named for what hides the track, as OpenDocument names `filter`.
    """

    VISIBLE = "visible"
    COLLAPSE = "collapse"
    FILTER = "filter"
    CATEGORY = "category"
    PIVOT = "pivot"


# What hides a track besides a person, in the order a computed style names it, each with
# its words in a rejection and what a person changes in Numbers to show the track.
hidingCauses: frozendict[TrackVisibility, tuple[str, str]] = frozendict({
    TrackVisibility.FILTER: ("a filter", "Change the filter"),
    TrackVisibility.CATEGORY: ("a collapsed category", "Expand the category"),
    TrackVisibility.PIVOT: ("a pivot", "Change the pivot"),
})
hidingOrder: tuple[TrackVisibility, ...] = (*hidingCauses, TrackVisibility.COLLAPSE)
# The values a person sets, which nothing else causes.
settableVisibilities: tuple[TrackVisibility, ...] = tuple(
    each for each in TrackVisibility if each not in hidingCauses
)

# The size Numbers offers a track, any length greater than zero.
findTrackSizeRejection: ValueRule = buildNumberRule(
    "track size", Decimal(0), exclusive=True, fix="Provide a length greater than 0pt"
)


def findVisibilityRejection(visibility: object) -> Message | None:
    """Return why a visibility cannot be set, or None."""
    if visibility in settableVisibilities or not isinstance(
        visibility, TrackVisibility
    ):
        return buildKindRule("visibility", TrackVisibility)(visibility)
    return composeRejection(
        f"The visibility `{visibility}`", f"is what a {visibility} gives a track, and "
        "is never set", "Provide `visible` or `collapse` instead",
    )


@dataclass(frozen=True, slots=True)
class TrackStyle(Validated):
    """How a row or a column shows, None where a call leaves it unstated."""

    visibility: TrackVisibility | None = None

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "visibility": findVisibilityRejection,
    })


def buildTrackStyle(hidden: tuple[TrackVisibility, ...]) -> TrackStyle:
    """Return the style a person set on a track, given everything hiding it."""
    return TrackStyle(
        TrackVisibility.COLLAPSE if TrackVisibility.COLLAPSE in hidden
        else TrackVisibility.VISIBLE
    )


def buildTrackStyleComputed(hidden: tuple[TrackVisibility, ...]) -> TrackStyle:
    """Return how a track shows, given everything hiding it.

    A person's `collapse` comes last, so what else must change to show it is named.
    """
    return TrackStyle(hidden[0] if hidden else TrackVisibility.VISIBLE)


def resolveTrack(table: Table, address: CellRangeLike) -> tuple[bool, int]:
    """Return whether an address selects a row, and its row's or column's identity.

    The one place an address becomes a track, so one a table lacks reaches no state.
    """
    from pybers.table.bounds import validateRangeInside

    ranges = toCellRanges(address)
    found = table._rangeResolve(ranges[0]) if len(ranges) == 1 else None
    if found is None or not found.isTrack:
        raise ReferenceError(composeRejection(
            f"`{address}`", "selects no single row or column",
            "Select one, such as `3` or `B`",
        ))
    validateRangeInside(table, found)
    if found.startRow is not None:
        return True, table._rowIdentities[found.startRow - firstRow]
    assert found.startCol is not None
    return False, table._columnIdentities[found.startCol - firstColumn]


def findTrackHiding(
    table: Table, address: CellRangeLike
) -> tuple[TrackVisibility, ...]:
    """Return what hides the one row or column an address selects, nothing if shown."""
    isRow, identity = resolveTrack(table, address)
    placement = table._placement
    hidden = placement.hiddenRows if isRow else placement.hiddenColumns
    return hidden.get(identity, ())


def setTrackStyle(table: Table, address: CellRangeLike, trackStyle: TrackStyle) -> None:
    """Record what a person sets on one row or column, whatever else hides it."""
    trackStyle.validate()
    isRow, identity = resolveTrack(table, address)
    placement = table._placement
    held = placement.hiddenRows if isRow else placement.hiddenColumns
    stated = {*held.get(identity, ())} - {TrackVisibility.COLLAPSE}
    if trackStyle.visibility is TrackVisibility.COLLAPSE:
        stated.add(TrackVisibility.COLLAPSE)
    if stated:
        held[identity] = tuple(each for each in hidingOrder if each in stated)
    else:
        held.pop(identity, None)


def setTrackSize(table: Table, address: CellRangeLike, size: Decimal) -> None:
    """Record the height of one row, or the width of one column, in points."""
    rejection = findTrackSizeRejection(size)
    if rejection is not None:
        raise WriteError(rejection)
    isRow, identity = resolveTrack(table, address)
    placement = table._placement
    sizes = placement.rowHeights if isRow else placement.columnWidths
    sizes[identity] = size


def setDefaultTrackSizes(
    table: Table, rowHeight: Decimal, columnWidth: Decimal
) -> None:
    """Record the size each row and each column takes that states none of its own."""
    for size in (rowHeight, columnWidth):
        rejection = findTrackSizeRejection(size)
        if rejection is not None:
            raise WriteError(rejection)
    table._placement.defaultRowHeight = rowHeight
    table._placement.defaultColumnWidth = columnWidth


def findBodyHiddenRejection(
    table: Table, rows: bool, hiding: Collection[int] = ()
) -> Message | None:
    """Return why a person cannot hide a table's whole body on one axis, or None.

    `hiding` is each row or column an edit is about to hide, judged with whatever else
    hides one, as Numbers disables Hide Row on the last one showing. A filter may hide
    every row, so with nothing to hide only a person's hiding is judged
    (findings-03-structure.md).
    """
    headers = table.headers
    first, last = (
        (headers.headerRows + 1, table.rowCount - headers.footerRows) if rows
        else (headers.headerColumns + 1, table.colCount)
    )
    body = set(range(first, last + 1))
    if hiding and body.isdisjoint(hiding):
        return None
    hidden = {*hiding} | {
        number for number, causes in listHiddenTracks(table, rows).items()
        if hiding or TrackVisibility.COLLAPSE in causes
    }
    if not body or not body <= hidden:
        return None
    noun = "row" if rows else "column"
    return composeRejection(
        f"`{table.reference}`", f"cannot have every body {noun} hidden",
        f"Leave at least one body {noun} visible", nothingWritten,
    )


def listHiddenTracks(
    table: Table, rows: bool
) -> dict[int, tuple[TrackVisibility, ...]]:
    """Return what hides each hidden row, or each column, by its number from one."""
    placement = table._placement
    hidden, identities, first = (
        (placement.hiddenRows, table._rowIdentities, firstRow) if rows
        else (placement.hiddenColumns, table._columnIdentities, firstColumn)
    )
    return {
        number: hidden[identity]
        for number, identity in enumerate(identities, start=first)
        if identity in hidden
    }


def buildTrackReference(number: int, rows: bool) -> CellRange:
    """Return the address of one whole row, or one whole column, by its number."""
    if rows:
        return CellRange(number, None, number, None)
    return CellRange(None, number, None, number)


def findTrackStyles(table: Table) -> frozendict[CellRange, TrackStyle]:
    """Return the style of each row, then each column, a person hid, by its address."""
    return frozendict({
        buildTrackReference(number, rows): buildTrackStyle(hidden)
        for rows in (True, False)
        for number, hidden in listHiddenTracks(table, rows).items()
        if TrackVisibility.COLLAPSE in hidden
    })


def findTrackStylesComputed(table: Table) -> frozendict[CellRange, TrackStyle]:
    """Return the computed style of each row, then column, not showing, by address."""
    return frozendict({
        buildTrackReference(number, rows): buildTrackStyleComputed(hidden)
        for rows in (True, False)
        for number, hidden in listHiddenTracks(table, rows).items()
    })


def listTrackSizes(table: Table) -> frozendict[CellRange, Decimal]:
    """Return each sized row's height, then each sized column's width, by address."""
    placement = table._placement
    return frozendict({
        buildTrackReference(number, rows): sizes[identity]
        for rows, sizes, identities, first in (
            (True, placement.rowHeights, table._rowIdentities, firstRow),
            (False, placement.columnWidths, table._columnIdentities, firstColumn),
        )
        for number, identity in enumerate(identities, start=first)
        if identity in sizes
    })


def formatTrackStyle(trackStyle: TrackStyle) -> str:
    """Return a row's or column's style as CSS declarations, `visibility: collapse`."""
    if trackStyle.visibility is None:
        return ""
    return f"visibility: {trackStyle.visibility}"


def parseTrackStyle(text: str) -> TrackStyle:
    """Return the style text states, `visibility: collapse`, as `show` prints it."""
    from pybers.style.text import readDeclarations

    stated = readDeclarations(
        text, ("visibility",), TrackStyleError, "a track style property"
    )["visibility"]
    if stated not in settableVisibilities:
        raise composeChoiceRejection(
            TrackStyleError, stated, "a visibility",
            [each.value for each in settableVisibilities],
        )
    return TrackStyle(TrackVisibility(stated))


__all__ = [
    "buildTrackStyle", "buildTrackStyleComputed", "findBodyHiddenRejection",
    "findTrackHiding", "findTrackSizeRejection", "findTrackStyles",
    "findTrackStylesComputed", "formatTrackStyle", "hidingCauses", "hidingOrder",
    "listHiddenTracks", "listTrackSizes", "parseTrackStyle", "setDefaultTrackSizes",
    "setTrackSize", "setTrackStyle", "TrackStyle", "TrackStyleError",
    "TrackVisibility",
]
