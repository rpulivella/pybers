# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Writing which rows and columns a person hides into a table's hidden states.

Hiding adds one entry to its axis, or sets `user_hidden` on the entry a filter already
holds, and showing takes either back, as Numbers writes both (findings-03-structure.md).
"""

from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence.index import readUuidValue, setUuid

from .cells import Table
from .tracks import TrackVisibility

# What Numbers adds to a table's own identity for its hidden states and its rows', and
# for its columns', which are also the kinds of their formula owners.
rowsHiddenKind: int = 4
columnsHiddenKind: int = 11


def buildHiddenStates(
    model: tst.TableModelArchive, info: tst.TableInfoArchive, ownerUid: tsp.UUID
) -> None:
    """Give a created table the hidden states Numbers gives it on its first save."""
    base = readUuidValue(ownerUid)
    owner = model.hidden_states_owner
    states = owner.hidden_states.add()
    direction = tst.HiddenStateExtentArchive
    for message, kind in (
        (owner.owner_uid, rowsHiddenKind), (states.hidden_states_uid, rowsHiddenKind),
        (info.hidden_states_uuid, rowsHiddenKind),
        (states.row_hidden_state_extent.hidden_state_extent_uid, rowsHiddenKind),
        (states.column_hidden_state_extent.hidden_state_extent_uid, columnsHiddenKind),
    ):
        setUuid(message, base + kind)
    states.row_hidden_state_extent.row_or_column_direction = direction.RowDirection
    states.column_hidden_state_extent.row_or_column_direction = (
        direction.ColumnDirection
    )


def writeExtent(extent: tst.HiddenStateExtentArchive, hidden: set[int]) -> bool:
    """Make a person hide exactly the tracks given, and report whether any changed."""
    states = {
        readUuidValue(each.row_or_column_uid): each
        for each in extent.base_hidden_states
    }
    held = {track for track, each in states.items() if each.user_hidden}
    if held == hidden:
        return False
    for track in sorted(hidden - held):
        state = states.get(track)
        if state is None:
            state = extent.base_hidden_states.add()
            setUuid(state.row_or_column_uid, track)
        state.user_hidden = True
    for track in held - hidden:
        states[track].ClearField("user_hidden")
    kept = [
        tst.HiddenStateExtentArchive.RowOrColumnState.FromString(
            each.SerializeToString()
        )
        for each in extent.base_hidden_states
        if each.user_hidden or each.filtered or each.pivot_hidden
    ]
    del extent.base_hidden_states[:]
    extent.base_hidden_states.extend(kept)
    return True


def writeHiddenTracks(
    model: tst.TableModelArchive, info: tst.TableInfoArchive, table: Table,
    ownerUid: tsp.UUID,
) -> bool:
    """Write which tracks a person hides, and report whether any archive changed."""
    placement = table._placement
    rows, columns = (
        {
            track for track in identities
            if TrackVisibility.COLLAPSE in hidden.get(track, ())
        }
        for hidden, identities in (
            (placement.hiddenRows, table._rowIdentities),
            (placement.hiddenColumns, table._columnIdentities),
        )
    )
    if not model.hidden_states_owner.hidden_states:
        if not rows and not columns:
            return False
        buildHiddenStates(model, info, ownerUid)
    changed = False
    for states in model.hidden_states_owner.hidden_states:
        changed |= writeExtent(states.row_hidden_state_extent, rows)
        changed |= writeExtent(states.column_hidden_state_extent, columns)
    return changed


__all__ = ["writeHiddenTracks"]
