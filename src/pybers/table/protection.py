# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Reject a change to a table's rows, columns or headers that pybers cannot follow through.

A filter, a category, a pivot and a chart each rely on where a table's rows and columns
sit, and pybers does not write any of them, so a change would leave one reading others.
"""

from enum import StrEnum
from typing import TYPE_CHECKING

from pybers.addressing.text import ReferenceError
from pybers.drawable.drawables import iterateDrawables
from pybers.errors import composeRejection, nothingWritten

if TYPE_CHECKING:
    from pybers.table.cells import Table


class TableReliance(StrEnum):
    """What relies on a table's rows and columns, which pybers does not support."""

    FILTER = "filter"
    CATEGORY = "category"
    PIVOT = "pivot"
    PIVOT_SOURCE = "pivot-source"


# Each as a rejection states it, and what a person does in Numbers first.
relianceTexts: frozendict[TableReliance, tuple[str, str]] = frozendict({
    TableReliance.FILTER: ("has a filter", "Remove the filter in Numbers first"),
    TableReliance.CATEGORY: (
        "has categories", "Remove the categories in Numbers first"
    ),
    TableReliance.PIVOT: ("is a pivot table", "Make this change in Numbers"),
    TableReliance.PIVOT_SOURCE: (
        "is the source of a pivot table", "Remove the pivot table in Numbers first"
    ),
})


# What a table itself holds, where a pivot's source holds nothing of the pivot.
heldTexts: frozendict[TableReliance, str] = frozendict({
    TableReliance.FILTER: "filter",
    TableReliance.CATEGORY: "categories",
    TableReliance.PIVOT: "pivot table",
})


def listUnsupported(table: Table) -> tuple[str, ...]:
    """Return what a table holds that pybers keeps in its file and cannot write."""
    held = [heldTexts[each] for each in table._reliances if each in heldTexts]
    if any(cell._conditions for cell in table.cells.values()):
        held.append("conditional highlighting")
    return tuple(held)


def isChartSource(table: Table) -> bool:
    """Report whether a chart still in the document draws this table."""
    return table.document is not None and any(
        drawable.identifier in table._chartIdentifiers
        for sheet in table.document.sheets
        for drawable, _ in iterateDrawables(sheet.drawables)
    )


def validateUnprotected(table: Table, change: str) -> None:
    """Reject a change something unsupported relies on, such as `rows cannot be added`.
    """
    if table._reliances:
        cause, fix = relianceTexts[table._reliances[0]]
    elif isChartSource(table):
        cause, fix = "is the source of a chart", "Remove the chart first"
    else:
        return
    raise ReferenceError(composeRejection(
        f"`{table.reference}`", f"{cause}, which pybers does not support, so its "
        f"{change}", fix, nothingWritten,
    ))


__all__ = ["TableReliance", "listUnsupported", "validateUnprotected"]
