# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
How a table shows one of its rows or columns: whether it is visible, and what hides it.

A track is a whole row or a whole column, and its style states what a person set. What
shows is computed, since a filter or a pivot hides a track that a person left visible.
Each is reached by the `CellRange` that selects the track, `3` or `B`.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar

from pybers.addressing.ranges import CellRangeLike, toCellRanges
from pybers.addressing.reference import firstColumn, firstRow
from pybers.addressing.text import ReferenceError
from pybers.errors import Message, composeRejection
from pybers.interchange._tree import jsonFormReadOnly
from pybers.validation import Validated, ValueRule, buildKindRule

if TYPE_CHECKING:
    from pybers.table.cells import Table


class TrackVisibility(StrEnum):
    """Whether a row or a column shows, by CSS's `visibility` keywords for a track."""

    VISIBLE = "visible"
    COLLAPSE = "collapse"


class TrackVisibilitySource(StrEnum):
    """What hides a row or a column."""

    PERSON = "person"
    FILTER = "filter"
    PIVOT = "pivot"


def findSourcesRejection(sources: object) -> Message | None:
    """Reject the sources a caller gives, which pybers reads and never sets."""
    return composeRejection(
        "The property `visibility-sources`", "is read from a document and never set",
        "Provide `visibility` instead",
    )


@dataclass(frozen=True, slots=True)
class TrackStyle(Validated):
    """How a row or a column shows, None for each property not stated.

    `visibilitySources` is what hides it, given only by a computed style.
    """

    visibility: TrackVisibility | None = None
    visibilitySources: tuple[TrackVisibilitySource, ...] | None = field(
        default=None, metadata={jsonFormReadOnly: True}
    )

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "visibility": buildKindRule("visibility", TrackVisibility),
        "visibilitySources": findSourcesRejection,
    })


def buildTrackStyle(sources: tuple[TrackVisibilitySource, ...]) -> TrackStyle:
    """Return the style a person set on a track these sources hide."""
    return TrackStyle(
        TrackVisibility.COLLAPSE if TrackVisibilitySource.PERSON in sources
        else TrackVisibility.VISIBLE
    )


def buildTrackStyleComputed(sources: tuple[TrackVisibilitySource, ...]) -> TrackStyle:
    """Return how a track these sources hide shows, hidden by any one of them."""
    return TrackStyle(
        TrackVisibility.COLLAPSE if sources else TrackVisibility.VISIBLE, sources
    )


def findTrackSources(
    table: Table, address: CellRangeLike
) -> tuple[TrackVisibilitySource, ...]:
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
) -> dict[int, tuple[TrackVisibilitySource, ...]]:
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
        number: buildTrackStyle(sources)
        for number, sources in listHiddenTracks(table, rows).items()
        if TrackVisibilitySource.PERSON in sources
    })


def findTrackStylesComputed(table: Table, rows: bool) -> frozendict[int, TrackStyle]:
    """Return the computed style of each row, or column, not showing, by its number."""
    return frozendict({
        number: buildTrackStyleComputed(sources)
        for number, sources in listHiddenTracks(table, rows).items()
    })


def formatTrackStyle(trackStyle: TrackStyle) -> str:
    """Return a row's or column's style as CSS declarations, `visibility: collapse`."""
    declarations = []
    if trackStyle.visibility is not None:
        declarations.append(f"visibility: {trackStyle.visibility}")
    if trackStyle.visibilitySources:
        declarations.append(
            f"visibility-sources: {' '.join(trackStyle.visibilitySources)}"
        )
    return "; ".join(declarations)


__all__ = [
    "TrackStyle", "TrackVisibility", "TrackVisibilitySource", "buildTrackStyle",
    "buildTrackStyleComputed", "findTrackSources", "findTrackStyles",
    "findTrackStylesComputed", "formatTrackStyle", "listHiddenTracks",
]
