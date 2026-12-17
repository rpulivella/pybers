# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Where each stored row and column of a table lands after a structural edit.

**The edit is derived, never recorded.** The stored UID map says which track
held which identity, and the model says where each identity is now, so
comparing the two gives the whole mapping from stored tracks to new ones.

Private. Part of the table feature's archive half.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from .._generated import TSTArchives_pb2 as tst
from .._persistence.index import ArchiveIndex, setUuid
from ..addressing.reference import originOffset
from ..errors import WriteError, composeFault, composeRejection, nothingWritten
from ._read import readTrackIdentities
from .cells import Table


@dataclass(frozen=True, slots=True)
class TrackMap:
    """Where each stored track of one axis lands, counted from zero, None if removed."""

    tracks: tuple[int | None, ...]
    count: int

    @property
    def changed(self) -> bool:
        """Report whether any track moved, went, or arrived."""
        return self.count != len(self.tracks) or any(
            track != moved for track, moved in enumerate(self.tracks)
        )

    @property
    def growth(self) -> int:
        """Return how many tracks the edit added, less how many it removed."""
        return self.count - len(self.tracks)

    def isStoredSpanCut(self, begin: int, end: int) -> bool:
        """Report whether the edit removes a track of a span or adds one inside it.

        A track added before the span's first track moves the whole span, and one
        added after its last track leaves it alone, so neither cuts it.
        """
        if any(self.storedTrackMap(track) is None for track in range(begin, end + 1)):
            return True
        return any(
            begin < (len(self.tracks) if displaced is None else displaced) <= end
            for displaced in (
                findDisplacedTrack(self, added) for added in listAddedTracks(self)
            )
        )

    def storedTrackMap(self, track: int) -> int | None:
        """Return where one stored track lands, or None when it was removed."""
        return self.tracks[track] if track < len(self.tracks) else None

    def storedSpanMap(self, begin: int, end: int) -> tuple[int, int] | None:
        """Return where a span lands, its first and last surviving tracks kept."""
        moves = (self.storedTrackMap(track) for track in range(begin, end + 1))
        kept = [moved for moved in moves if moved is not None]
        if not kept:
            return None
        return (min(kept), max(kept))


@dataclass(frozen=True, slots=True)
class ModelLines:
    """A stored track map read in the model's counting, from one, as a formula needs."""

    stored: TrackMap

    def trackMap(self, track: int) -> int | None:
        """Return where a track counted from one lands, or None when it was removed."""
        moved = self.stored.storedTrackMap(track - originOffset)
        return None if moved is None else moved + originOffset

    def spanMap(self, begin: int, end: int) -> tuple[int, int] | None:
        """Return where a span counted from one lands, None when it lost every track."""
        mapped = self.stored.storedSpanMap(begin - originOffset, end - originOffset)
        if mapped is None:
            return None
        return (mapped[0] + originOffset, mapped[1] + originOffset)


@dataclass(frozen=True, slots=True)
class GridMaps:
    """Both axes of one table's structural change, stored tracks to new ones."""

    rows: TrackMap
    columns: TrackMap

    @property
    def changed(self) -> bool:
        """Report whether either axis changed."""
        return self.rows.changed or self.columns.changed


def buildTrackMap(
    stored: Sequence[int], wanted: Sequence[int], axis: str, name: str
) -> TrackMap:
    """Return where each stored track went, rejecting tracks that changed order.

    Added and removed tracks are the only edits this library makes, so every track
    both sides hold keeps its order, and an identity only the model holds is new.
    """
    position = {identity: at for at, identity in enumerate(wanted)}
    tracks = tuple(position.get(identity) for identity in stored)
    kept = [track for track in tracks if track is not None]
    if kept != sorted(kept):
        raise WriteError(composeRejection(
            f"The {axis} of {name!r}", "are in a different order from the file's, "
            "and reordering them is not supported", notDone=nothingWritten,
        ))
    return TrackMap(tracks, len(wanted))


def buildGridMaps(
    index: ArchiveIndex, model: tst.TableModelArchive, table: Table
) -> GridMaps:
    """Return how the model's rows and columns relate to the stored ones."""
    rows, columns = readTrackIdentities(index, model)
    if len(rows) != model.number_of_rows or len(columns) != model.number_of_columns:
        raise WriteError(composeFault(
            str(table.reference), f"declares {model.number_of_rows} by "
            f"{model.number_of_columns} and identifies {len(rows)} by "
            f"{len(columns)}, so which track is which cannot be told", nothingWritten,
        ))
    return GridMaps(
        buildTrackMap(rows, table._rowIdentities, "rows", table.name),
        buildTrackMap(columns, table._columnIdentities, "columns", table.name),
    )


def setUids(uidMap: tst.ColumnRowUIDMapArchive, table: Table) -> None:
    """Write a table's row and column identities, in the order Numbers keeps.

    The UIDs are sorted by value, upper half first, and each index list is the
    permutation between that order and the table's own. Measured from `48`.
    """
    for axis, uids in (
        ("column", table._columnIdentities), ("row", table._rowIdentities)
    ):
        ordered = sorted(range(len(uids)), key=lambda position: uids[position])
        sortedField = getattr(uidMap, f"sorted_{axis}_uids")
        indexForUid = getattr(uidMap, f"{axis}_index_for_uid")
        uidForIndex = getattr(uidMap, f"{axis}_uid_for_index")
        del sortedField[:]
        del indexForUid[:]
        del uidForIndex[:]
        for position in ordered:
            setUuid(sortedField.add(), uids[position])
        indexForUid.extend(ordered)
        rank = {position: slot for slot, position in enumerate(ordered)}
        uidForIndex.extend(rank[position] for position in range(len(uids)))


def findDisplacedTrack(tracks: TrackMap, track: int) -> int | None:
    """Return the stored track an added track took the place of, or None at the end."""
    for stored, moved in enumerate(tracks.tracks):
        if moved is not None and moved > track:
            return stored
    return None


def listAddedTracks(tracks: TrackMap) -> list[int]:
    """Return every new track the edit added, as its index afterward."""
    held = {moved for moved in tracks.tracks if moved is not None}
    return [track for track in range(tracks.count) if track not in held]


__all__ = [
    "GridMaps",
    "TrackMap",
    "ModelLines",
    "setUids",
    "buildGridMaps",
    "findDisplacedTrack",
    "listAddedTracks",
]
