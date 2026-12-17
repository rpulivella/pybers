# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Where each row or column of a table lands after tracks are added or removed.

A structural edit is one mapping from old tracks to new ones, and everything that
refers to a track by its number follows it: cells, merges and every formula reference.
Holding the mapping here keeps those three from each deriving their own.

**A removed track removes a range's end, never the whole range.** Measured
2026-09-18 in `56g-row-deleted-in-merge`: deleting row 3 turned `SUM(A3:A4)` into
`SUM(A3:A3)` and `SUM(A2:A3)` into `SUM(A2:A2)`, and a range losing every track it
covered became `#REF!` in `56c-row-deleted`.
"""

from dataclasses import dataclass
from typing import Protocol


class TrackMapping(Protocol):
    """Where each track of one axis lands after an edit, counted from one."""

    def trackMap(self, track: int) -> int | None:
        """Return where a track lands, or None when the edit removes it."""
        ...

    def spanMap(self, begin: int, end: int) -> tuple[int, int] | None:
        """Return where a span of tracks lands, or None when it loses every track."""
        ...


@dataclass(frozen=True, slots=True)
class LinesUnchanged:
    """The axis an edit leaves alone, where every track lands where it was."""

    def trackMap(self, track: int) -> int | None:
        """Return the track itself."""
        return track

    def spanMap(self, begin: int, end: int) -> tuple[int, int] | None:
        """Return the span itself."""
        return (begin, end)


@dataclass(frozen=True, slots=True)
class GridEdit:
    """Tracks added to or removed from one axis of a table, counted from one.

    Added tracks take the numbers `at` through `at + count - 1`, and whatever held
    those numbers moves on. Removed tracks are exactly those numbers.
    """

    rows: bool
    at: int
    count: int
    removing: bool = False

    @property
    def last(self) -> int:
        """Return the last track this edit adds or removes."""
        return self.at + self.count - 1

    def trackMap(self, track: int) -> int | None:
        """Return where a track lands, or None when this edit removes it."""
        if track < self.at:
            return track
        if not self.removing:
            return track + self.count
        if track <= self.last:
            return None
        return track - self.count

    def spanMap(self, begin: int, end: int) -> tuple[int, int] | None:
        """Return where a span of tracks lands, or None when it loses every track.

        An insertion inside the span grows it, since each end moves only when the
        insertion is at or before it. A removal keeps the first and last tracks
        that survive, as Numbers shortens a range.
        """
        if not self.removing:
            first, final = self.trackMap(begin), self.trackMap(end)
            assert first is not None and final is not None
            return (first, final)
        first = begin if begin < self.at else max(begin - self.count, self.at)
        final = end if end < self.at else max(end - self.count, self.at - 1)
        if first > final:
            return None
        return (first, final)

    def axisMapsSplit(self) -> tuple[TrackMapping, TrackMapping]:
        """Return this edit as a row mapping and a column mapping, in that order."""
        if self.rows:
            return self, LinesUnchanged()
        return LinesUnchanged(), self
