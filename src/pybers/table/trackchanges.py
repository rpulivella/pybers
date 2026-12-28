# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What an edit did to a table's rows and columns, each one's style before and after.
"""

from dataclasses import dataclass

from pybers.addressing.ranges import CellRange
from pybers.status import PartSkip
from pybers.table.tracks import TrackStyle


@dataclass(frozen=True, slots=True)
class TrackChange:
    """An edit's change to one row or column, the style a person set on it."""

    reference: CellRange
    trackStyleBefore: TrackStyle
    trackStyleAfter: TrackStyle

    @property
    def changed(self) -> bool:
        """Report whether the style differs."""
        return self.trackStyleBefore != self.trackStyleAfter


@dataclass(frozen=True, slots=True)
class TrackChanges:
    """An edit's changes to every matching row and column, and the parts it skipped."""

    changes: tuple[TrackChange, ...]
    skipped: tuple[PartSkip, ...] = ()

    @property
    def changed(self) -> bool:
        """Report whether any row or column changed."""
        return any(each.changed for each in self.changes)


__all__ = ["TrackChange", "TrackChanges"]
