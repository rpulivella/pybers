# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Which tables a filter, a category, a pivot or a chart relies on, read as a file opens.

Only that each is there is read, never what it says. A filter finds its column by
position, and a chart and a pivot find their table by its identity.

Private. Part of the table feature's archive half.
"""

from pybers._generated import TNArchives_pb2 as tn
from pybers._generated import TSCHArchives_pb2 as tsch
from pybers._generated import TSPMessages_pb2 as tsp
from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence.index import (
    ArchiveIndex,
    iterateMessages,
    readUuidValue,
    readUuidWords,
)
from pybers._persistence.types import findArchiveTypeId, readArchiveTypeId
from pybers.addressing.identity import formatTableIdentity
from pybers.table.protection import TableReliance


def listTableReliances(
    index: ArchiveIndex, info: tst.TableInfoArchive
) -> list[TableReliance]:
    """Return what a table holds itself that relies on its rows and columns."""
    model = index.resolve(info.tableModel, tst.TableModelArchive)
    found: list[TableReliance] = []
    if info.is_a_pivot_table:
        found.append(TableReliance.PIVOT)
    filters = (
        index.resolve(extent.filter_set, tst.FilterSetArchive)
        for states in model.hidden_states_owner.hidden_states
        for extent in (
            states.row_hidden_state_extent, states.column_hidden_state_extent
        ) if extent.HasField("filter_set")
    )
    if any(each.filter_rules or each.filter_rules_prepivot for each in filters):
        found.append(TableReliance.FILTER)
    if model.HasField("category_owner") and any(
        index.resolve(each, tst.GroupByArchive).group_column
        for each in index.resolve(
            model.category_owner, tst.CategoryOwnerRefArchive
        ).group_by
    ):
        found.append(TableReliance.CATEGORY)
    return found


def readPivotSources(index: ArchiveIndex) -> set[str]:
    """Return the identity of each table a pivot summarizes."""
    owners = findArchiveTypeId(tst.PivotOwnerArchive)
    return {
        formatTableIdentity(readUuidValue(owner.source_table_uid))
        for identifier, archive in index.byIdentifier.items()
        if readArchiveTypeId(archive) == owners
        for owner in (index.identifierResolve(identifier, tst.PivotOwnerArchive),)
        if owner.HasField("source_table_uid")
    }


def readChartSources(index: ArchiveIndex) -> dict[int, set[str]]:
    """Return the identity of each table each chart draws, by the chart's archive."""
    charts = findArchiveTypeId(tsch.ChartDrawableArchive)
    mediators = findArchiveTypeId(tn.ChartMediatorArchive)
    sources: dict[int, set[str]] = {}
    for identifier, archive in index.byIdentifier.items():
        if readArchiveTypeId(archive) != charts:
            continue
        chart = index.identifierResolve(identifier, tsch.ChartDrawableArchive)
        for reference in iterateMessages(chart):
            if not isinstance(reference, tsp.Reference):
                continue
            held = index.byIdentifier.get(reference.identifier)
            if held is None or readArchiveTypeId(held) != mediators:
                continue
            mediator = index.resolve(reference, tn.ChartMediatorArchive)
            sources.setdefault(identifier, set()).update(
                formatTableIdentity(readUuidWords(each))
                for each in iterateMessages(mediator)
                if isinstance(each, tsp.CFUUIDArchive)
            )
    return sources


__all__ = ["listTableReliances", "readChartSources", "readPivotSources"]
