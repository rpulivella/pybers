# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What a formula reads, translated into the calculation engine's terms.

Private. Part of the formula feature's archive half, reached by the table save
that registers each formula with the engine.
"""

from collections.abc import Mapping

from .._engine import CellEdge, FormulaDependencies, RangeEdge, SpanEdge
from ..addressing.reference import CellAddress
from ..errors import WriteError, composeFault, composeRejection, nothingWritten
from .nodes import Formula
from .precedents import resolveFormulaPrecedents


def resolveFormulaDependencies(
    formula: Formula,
    host: CellAddress,
    hostOwner: int,
    ownerIds: Mapping[str, int],
    tableName: str,
    extents: Mapping[str | None, tuple[int, int]],
) -> FormulaDependencies:
    """Return what one formula reads, in the engine's own terms.

    The formula says which table by identity and where by offset; the engine wants
    an internal owner id and an absolute coordinate, so this is where the two meet.
    `extents` holds each table's row and column count, the host's under None.

    **A range reaching past its table is registered up to the table's edge**,
    measured 2026-09-23 in `60b-move-cut-pasted`, where `SUM(E7:E18)` in a table of
    twelve rows was registered as reading rows 7 to 12.
    """

    def findOwner(identity: str | None) -> int:
        if identity is None:
            return hostOwner
        found = ownerIds.get(identity)
        if found is None:
            raise WriteError(composeRejection(
                f"A formula in {tableName!r}", f"reads table {identity}, which the "
                "document's calculation engine does not register, so what it depends "
                "on cannot be recorded", notDone=nothingWritten,
            ))
        return found

    def findOwnerSize(identity: str | None) -> tuple[int, int]:
        findOwner(identity)
        found = extents.get(identity)
        if found is None:
            raise WriteError(composeFault(
                f"A formula in {tableName!r}", f"reads table {identity}, whose size "
                "the save does not know, so the range it reads cannot be bounded",
                nothingWritten,
            ))
        return found

    reads = resolveFormulaPrecedents(formula, host)
    return FormulaDependencies(
        cells=tuple(
            CellEdge(
                row=precedent.row,
                column=precedent.column,
                owner=(
                    None if precedent.tableId is None
                    else findOwner(precedent.tableId)
                ),
            )
            for precedent in reads.cells
        ),
        ranges=tuple(
            RangeEdge(
                top=extent.top,
                left=extent.left,
                bottom=min(extent.bottom, findOwnerSize(extent.tableId)[0] - 1),
                right=min(extent.right, findOwnerSize(extent.tableId)[1] - 1),
                owner=findOwner(extent.tableId),
            )
            for extent in reads.ranges
        ),
        spans=tuple(
            SpanEdge(
                begin=span.begin,
                end=span.end,
                columns=span.columns,
                owner=findOwner(span.tableId),
            )
            for span in reads.spans
        ),
    )


__all__ = [
    "resolveFormulaDependencies",
]
