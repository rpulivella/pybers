# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Which formulas hold a value Numbers has still to calculate, after any edit.

A formula keeps the value Numbers last calculated, which an edit to any cell it reads
makes out of date. The model is compared with each stored record, since a comparison
cannot go stale as a flag can. A formula's value is known only where every cell it reads
is known, through every other formula and table.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pybers.addressing.reference import CellAddress, originOffset
from pybers.formula.functions import findFunctionIndex
from pybers.formula.nodes import Formula, FormulaFunctionCall
from pybers.formula.precedents import RangePrecedent, resolveFormulaPrecedents
from pybers.table.kinds import isSameValue

if TYPE_CHECKING:
    from pybers.table.cell import Cell
    from pybers.table.cells import Table

# A cell in any table: its table's identity, then its row and its column from zero.
type Place = tuple[str, int, int]

# The functions whose result changes with the clock, by chance or from a remote source.
volatileFunctions: frozenset[int] = frozenset(map(findFunctionIndex, (
    "NOW", "TODAY", "RAND", "RANDARRAY", "RANDBETWEEN", "STOCK", "STOCKH", "CURRENCY",
    "CURRENCYH", "CURRENCYCONVERT",
)))


def isFormulaChanged(cell: Cell) -> bool:
    """Report whether a cell's value was calculated from another formula, or none."""
    return cell.formula is not cell._storedFormula and (
        cell.formula != cell._storedFormula
    )


def isCellChanged(cell: Cell) -> bool:
    """Report whether a cell differs from its record in what a formula reads of it."""
    return (
        cell._copiedFrom is not None or isFormulaChanged(cell)
        or not isSameValue(cell.value, cell._storedValue)
    )


def isVolatile(formula: Formula) -> bool:
    """Report whether a formula calls a function whose result no edit decides."""
    return any(
        isinstance(node.content, FormulaFunctionCall)
        and node.content.index in volatileFunctions for node in formula.nodes
    )


def isGridChanged(table: Table) -> bool:
    """Report whether any cell a table stores has moved or gone since it was stored."""
    kept = sum(cell._origin == address for address, cell in table.cells.items())
    return kept != table._storedCellCount


@dataclass(slots=True)
class FormulaReads:
    """Every formula not yet known to be out of date, by what it reads."""

    cells: dict[Place, list[Place]] = field(default_factory=lambda: defaultdict(list))
    ranges: dict[Place, list[tuple[str, RangePrecedent]]] = field(default_factory=dict)

    def formulaAdd(
        self, place: Place, cell: Cell, sizes: dict[str, tuple[int, int]]
    ) -> bool:
        """Record what a formula reads, or return False for a table not there."""
        assert cell.formula is not None
        reads = resolveFormulaPrecedents(cell.formula, cell.address)
        reached = {
            *(each.tableId for each in reads.cells),
            *(each.tableId for each in reads.ranges),
            *(each.tableId for each in reads.spans),
        }
        if any(each is not None and each not in sizes for each in reached):
            return False
        for each in reads.cells:
            self.cells[(each.tableId or place[0], each.row, each.column)].append(place)
        held = [(each.tableId or place[0], each) for each in reads.ranges]
        for span in reads.spans:
            identity = span.tableId or place[0]
            rows, columns = sizes[identity]
            held.append((identity, RangePrecedent(
                0, span.begin, rows - 1, span.end, None
            ) if span.columns else RangePrecedent(
                span.begin, 0, span.end, columns - 1, None
            )))
        if held:
            self.ranges[place] = held
        return True

    def dependentsFind(self, changed: set[Place]) -> set[Place]:
        """Return each formula reading any cell given, directly."""
        found = {
            reader for place in changed for reader in self.cells.get(place, ())
        }
        byTable: dict[str, set[tuple[int, int]]] = defaultdict(set)
        for identity, row, column in changed:
            byTable[identity].add((row, column))
        for reader, ranges in self.ranges.items():
            if reader not in found and any(
                isRangeReached(extent, byTable[identity])
                for identity, extent in ranges if identity in byTable
            ):
                found.add(reader)
        return found


def isRangeReached(extent: RangePrecedent, changed: set[tuple[int, int]]) -> bool:
    """Report whether a range holds any changed position, by the shorter walk."""
    area = (extent.bottom - extent.top + 1) * (extent.right - extent.left + 1)
    if area < len(changed):
        return any(
            (row, column) in changed
            for row in range(extent.top, extent.bottom + 1)
            for column in range(extent.left, extent.right + 1)
        )
    return any(
        extent.top <= row <= extent.bottom and extent.left <= column <= extent.right
        for row, column in changed
    )


def listPlaces(identity: str, addresses: Iterable[CellAddress]) -> set[Place]:
    """Return addresses as places in one table."""
    return {
        (identity, each.row - originOffset, each.col - originOffset)
        for each in addresses
    }


def findUncalculatedCells(table: Table) -> frozenset[CellAddress]:
    """Return each cell of a table whose formula's value Numbers has still to calculate.

    Every table in the document is read, since a formula can reach through any. A table
    whose cells moved leaves each formula reading it unknown.
    """
    document = table.document
    tables = [table] if document is None else [
        each for sheet in document.sheets for each in sheet.tables
    ]
    # A table built in memory can lack an identity, and no other table reads it.
    identities = {id(each): each.identifier or str(id(each)) for each in tables}
    sizes = {identities[id(each)]: (each.rowCount, each.colCount) for each in tables}
    reads = FormulaReads()
    changed: set[Place] = set()
    stale: set[Place] = set()
    for each in tables:
        identity = identities[id(each)]
        cells = each.cells
        changed |= listPlaces(identity, (
            cells if isGridChanged(each)
            else (at for at, cell in cells.items() if isCellChanged(cell))
        ))
        changed |= listPlaces(identity, each._awaitedCells)
        for address, cell in cells.items():
            if cell.formula is None:
                continue
            place = (identity, address.row - originOffset, address.col - originOffset)
            isKnown = reads.formulaAdd(place, cell, sizes)
            if not isKnown or place in changed or isVolatile(cell.formula):
                stale.add(place)
    changed |= stale
    while reached := reads.dependentsFind(changed) - stale:
        stale |= reached
        changed = reached
        for place in reached:
            reads.ranges.pop(place, None)
    own = identities[id(table)]
    return frozenset(
        CellAddress(row + originOffset, column + originOffset)
        for identity, row, column in stale if identity == own
    )


__all__ = ["findUncalculatedCells"]
