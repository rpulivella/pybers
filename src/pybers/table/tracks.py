# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
How a table shows one of its rows or columns: its height or width, and what hides it.

A track is a whole row or a whole column, and its style states what a person set. What
shows is computed, since a filter, a collapsed category or a pivot hides a track that a
person left visible, and a row given no height grows to fit its text. Each is reached
by the `CellRange` that selects it, `3` or `B`.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, Any, ClassVar

from pybers.absence import UNDETERMINED
from pybers.addressing.ranges import CellRange, CellRangeLike, toCellRanges
from pybers.addressing.reference import firstColumn, firstRow
from pybers.addressing.text import ReferenceError
from pybers.color.colors import findStoredNumber, maxFloat32
from pybers.drawable.drawables import AUTO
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

# The narrowest row or column Numbers draws, and what typing less in its inspector
# stores, measured in 41b, 41c, 56k and 135.
minTrackSize: Decimal = findStoredNumber(Decimal("8.35"))
findPositiveRejection: ValueRule = buildNumberRule(
    "track size", Decimal(0), exclusive=True
)


def findTrackSizeRejection(size: object) -> Message | None:
    """Return why a length is not one a row or a column can take, or None."""
    rejection = findPositiveRejection(size)
    if rejection is None and isinstance(size, Decimal) and size > maxFloat32:
        return composeRejection(
            "The track size given", "is larger than a document can store"
        )
    return rejection


def findRowHeightRejection(height: object) -> Message | None:
    """Return why a row cannot take a height, which `AUTO` leaves to its text."""
    return None if height is AUTO else findTrackSizeRejection(height)


def findColumnWidthRejection(width: object) -> Message | None:
    """Return why a column cannot take a width, or None. No column grows by itself."""
    if width is not AUTO:
        return findTrackSizeRejection(width)
    return composeRejection(
        "A column's width", "is never automatic", "Provide a length such as `72pt`"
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


@dataclass(frozen=True, slots=True, init=False)
class TrackStyle(Validated):
    """How a row or a column shows, None where a call leaves it unstated.

    A row takes a `height`, `AUTO` to fit its text, and a column a `width`, each in
    points and holding its insets and half of each border, as CSS's border box does.
    """

    visibility: TrackVisibility | None = None
    height: Decimal | AUTO | None = None
    width: Decimal | None = None

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "visibility": findVisibilityRejection,
        "height": findRowHeightRejection,
        "width": findColumnWidthRejection,
    })

    def __init__(
        self, visibility: TrackVisibility | None = None,
        height: Decimal | int | AUTO | None = None,
        width: Decimal | int | None = None,
    ) -> None:
        """Hold a track's properties, converting an int length to a Decimal."""
        object.__setattr__(self, "visibility", visibility)
        for name, size in (("height", height), ("width", width)):
            if isinstance(size, int) and not isinstance(size, bool):
                size = Decimal(size)
            object.__setattr__(self, name, size)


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


def findTrackStyle(table: Table, address: CellRangeLike) -> TrackStyle:
    """Return the style a person set on one row or column.

    A row given no height reads `AUTO`, and a column given no width its table's own.
    """
    isRow, identity = resolveTrack(table, address)
    placement = table._placement
    hidden = placement.hiddenRows if isRow else placement.hiddenColumns
    visibility = (
        TrackVisibility.COLLAPSE
        if TrackVisibility.COLLAPSE in hidden.get(identity, ())
        else TrackVisibility.VISIBLE
    )
    if isRow:
        return TrackStyle(visibility, height=placement.rowHeights.get(identity, AUTO))
    return TrackStyle(visibility, width=placement.columnWidths.get(
        identity, placement.defaultColumnWidth
    ))


def findTrackStyleComputed(table: Table, address: CellRangeLike) -> TrackStyle:
    """Return how one row or column shows, its size resolved and what hides it.

    A person's `collapse` comes last, so what else must change to show it is named. A
    height stays `AUTO` for a hidden row, and where its text needs a font not here.
    """
    from pybers.table.dimensions import findRowHeights

    hidden = findTrackHiding(table, address)
    stated = findTrackStyle(table, address)
    height = stated.height
    if height is AUTO and not hidden:
        identity = resolveTrack(table, address)[1]
        row = table._rowIdentities.index(identity) + firstRow
        drawn = findRowHeights(table, only=row)[identity]
        height = AUTO if drawn is UNDETERMINED else drawn
    return replace(
        stated, visibility=hidden[0] if hidden else TrackVisibility.VISIBLE,
        height=height,
    )


def setTrackStyle(table: Table, address: CellRangeLike, trackStyle: TrackStyle) -> None:
    """Record what a style states on one row or column, whatever else hides it."""
    trackStyle.validate()
    isRow, identity = resolveTrack(table, address)
    size, lacking = (
        (trackStyle.height, trackStyle.width) if isRow
        else (trackStyle.width, trackStyle.height)
    )
    if lacking is not None:
        raise WriteError(composeRejection(
            f"`{address}`", "is a row, which takes no width" if isRow
            else "is a column, which takes no height",
            f"Provide `{'height' if isRow else 'width'}` instead",
        ))
    placement = table._placement
    sizes = placement.rowHeights if isRow else placement.columnWidths
    if size is AUTO:
        sizes.pop(identity, None)
    elif size is not None and size != getattr(
        findTrackStyle(table, address), "height" if isRow else "width"
    ):
        sizes[identity] = findStoredNumber(size)
    if trackStyle.visibility is None:
        return
    held = placement.hiddenRows if isRow else placement.hiddenColumns
    stated = {*held.get(identity, ())} - {TrackVisibility.COLLAPSE}
    if trackStyle.visibility is TrackVisibility.COLLAPSE:
        stated.add(TrackVisibility.COLLAPSE)
    if stated:
        held[identity] = tuple(each for each in hidingOrder if each in stated)
    else:
        held.pop(identity, None)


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
    """Return the style of each row, then column, a person hid or sized, by address."""
    placement = table._placement
    unset = {
        True: TrackStyle(TrackVisibility.VISIBLE, height=AUTO),
        False: TrackStyle(
            TrackVisibility.VISIBLE, width=placement.defaultColumnWidth
        ),
    }
    styles = {
        track: (rows, findTrackStyle(table, track))
        for rows, identities, held in (
            (True, table._rowIdentities,
             placement.rowHeights.keys() | placement.hiddenRows.keys()),
            (False, table._columnIdentities,
             placement.columnWidths.keys() | placement.hiddenColumns.keys()),
        )
        for number, identity in enumerate(identities, start=1) if identity in held
        for track in (buildTrackReference(number, rows),)
    }
    return frozendict({
        track: style for track, (rows, style) in styles.items() if style != unset[rows]
    })


def findTrackStylesComputed(table: Table) -> frozendict[CellRange, TrackStyle]:
    """Return the computed style of each row, then column, not showing, by address."""
    return frozendict({
        track: findTrackStyleComputed(table, track)
        for rows in (True, False)
        for number in listHiddenTracks(table, rows)
        for track in (buildTrackReference(number, rows),)
    })


def formatTrackStyle(trackStyle: TrackStyle) -> str:
    """Return a row's or column's style as CSS declarations, `height: 30pt`."""
    from pybers.drawable.text import formatLength

    return "; ".join([
        *([] if trackStyle.visibility is None
          else [f"visibility: {trackStyle.visibility}"]),
        *(f"{name}: {formatLength(size)}" for name, size in (
            ("height", trackStyle.height), ("width", trackStyle.width)
        ) if size is not None),
    ])


def parseTrackStyle(text: str) -> TrackStyle:
    """Return the style text states, `height: 30pt`, as `show` prints it."""
    from pybers.drawable.text import parseFrameLength
    from pybers.style.text import readDeclarations

    stated = readDeclarations(
        text, ("visibility", "height", "width"), TrackStyleError,
        "a track style property",
    )
    visibility = stated.pop("visibility", None)
    if visibility is not None and visibility not in settableVisibilities:
        raise composeChoiceRejection(
            TrackStyleError, visibility, "a visibility",
            [each.value for each in settableVisibilities],
        )
    sizes: dict[str, Any] = {
        name: parseFrameLength(value, name) for name, value in stated.items()
    }
    trackStyle = TrackStyle(
        None if visibility is None else TrackVisibility(visibility), **sizes
    )
    trackStyle.validate()
    return trackStyle


__all__ = [
    "findBodyHiddenRejection", "findTrackHiding", "findTrackSizeRejection",
    "findTrackStyle", "findTrackStyleComputed", "findTrackStyles",
    "findTrackStylesComputed", "formatTrackStyle", "hidingCauses", "hidingOrder",
    "minTrackSize", "listHiddenTracks", "parseTrackStyle", "setDefaultTrackSizes",
    "setTrackStyle", "TrackStyle", "TrackStyleError", "TrackVisibility",
]
