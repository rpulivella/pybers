# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
How a table shows one of its rows or columns: whether it is visible, and what hides it.

A track is a whole row or a whole column, and its style states what a person set. What
shows is computed, since a filter, a collapsed category or a pivot hides a track that a
person left visible.
Each is reached by the `CellRange` that selects the track, `3` or `B`.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar

from pybers.addressing.ranges import CellRangeLike, toCellRanges
from pybers.addressing.reference import firstColumn, firstRow
from pybers.addressing.text import ReferenceError
from pybers.errors import (
    Message,
    PybersError,
    composeChoiceRejection,
    composeRejection,
)
from pybers.validation import Validated, ValueRule, buildKindRule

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


# The values a person sets, every other one being what a document computes.
settableVisibilities: tuple[TrackVisibility, ...] = (
    TrackVisibility.VISIBLE, TrackVisibility.COLLAPSE,
)


# What hides a track, in the order a computed style names it.
hidingOrder: tuple[TrackVisibility, ...] = (
    TrackVisibility.FILTER, TrackVisibility.CATEGORY, TrackVisibility.PIVOT,
    TrackVisibility.COLLAPSE,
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


def findTrackHiding(
    table: Table, address: CellRangeLike
) -> tuple[TrackVisibility, ...]:
    """Return what hides the one row or column an address selects, nothing if shown."""
    from pybers.table.bounds import validateRangeInside

    ranges = toCellRanges(address)
    found = table._rangeResolve(ranges[0]) if len(ranges) == 1 else None
    if found is None or not found.isTrack:
        raise ReferenceError(composeRejection(
            f"`{address}`", "selects no single row or column",
            "Select one, such as `3` or `B`",
        ))
    validateRangeInside(table, found)
    placement = table._placement
    if found.startRow is not None:
        identity = table._rowIdentities[found.startRow - firstRow]
        return placement.hiddenRows.get(identity, ())
    assert found.startCol is not None
    identity = table._columnIdentities[found.startCol - firstColumn]
    return placement.hiddenColumns.get(identity, ())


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


def findTrackStyles(table: Table, rows: bool) -> frozendict[int, TrackStyle]:
    """Return the style of each row, or each column, a person hid, by its number."""
    return frozendict({
        number: buildTrackStyle(hidden)
        for number, hidden in listHiddenTracks(table, rows).items()
        if TrackVisibility.COLLAPSE in hidden
    })


def findTrackStylesComputed(table: Table, rows: bool) -> frozendict[int, TrackStyle]:
    """Return the computed style of each row, or column, not showing, by its number."""
    return frozendict({
        number: buildTrackStyleComputed(hidden)
        for number, hidden in listHiddenTracks(table, rows).items()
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
    "TrackStyle", "TrackStyleError", "TrackVisibility", "buildTrackStyle",
    "buildTrackStyleComputed", "findTrackHiding", "findTrackStyles",
    "findTrackStylesComputed", "formatTrackStyle", "hidingOrder", "listHiddenTracks",
    "parseTrackStyle",
]
