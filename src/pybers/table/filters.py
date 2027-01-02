# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table's filter: which of its rows show, by rules on the values its columns hold.

A filter belongs to its table, not to a style, a cell or a range. It holds a group of
rules for each column it judges, and a row matches a column when its cell matches any of
that column's rules. `match` then joins the columns. Measured in `152` and `154`
(findings-03-structure.md).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from pybers.addressing.reference import CellAddress, toColumnLetter, toColumnNumber
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.table.calculation import findUncalculatedCells
from pybers.table.filtercells import (
    FilterCell,
    FilterDay,
    Matched,
    matchAll,
    matchAny,
    readFilterCell,
)
from pybers.table.filterrules import TableFilterRule, TableFilterRuleBase
from pybers.validation import buildKindRule

if TYPE_CHECKING:
    from pybers.table.cells import Table


class TableFilterMatch(StrEnum):
    """Whether a row must match all of a filter's columns or any of them."""

    ALL = "all"
    ANY = "any"


def validateParts(place: str, parts: tuple[object, ...], kind: type) -> None:
    """Reject a part of a filter that is missing, or of another type."""
    if not parts:
        raise WriteError(composeRejection(
            place, "is unable to judge a row",
            f"Provide at least one `{kind.__name__.removesuffix('Base')}`",
            nothingWritten,
        ))
    for part in parts:
        if not isinstance(part, kind):
            raise WriteError(composeRejection(
                place, f"holds {part!r}, which is not a "
                f"`{kind.__name__.removesuffix('Base')}`",
                notDone=nothingWritten,
            ))


@dataclass(frozen=True, slots=True, init=False)
class TableFilterColumn:
    """The rules on one column, such as `B`, any one of which a cell must match.

    A file can hold rules whose column pybers cannot follow, and theirs is None.
    """

    column: str | None
    rules: tuple[TableFilterRule, ...]

    def __init__(
        self, column: str | int | None, rules: Iterable[TableFilterRule]
    ) -> None:
        """Hold a column by its letter, whether given as `"b"` or 2."""
        if column is not None:
            number = column if isinstance(column, int) else toColumnNumber(column)
            column = toColumnLetter(number)
        object.__setattr__(self, "column", column)
        object.__setattr__(self, "rules", tuple(rules))

    def _cellsMatch(
        self, cells: Sequence[FilterCell], day: FilterDay
    ) -> list[Matched]:
        """Return whether each of this column's body cells matches any of its rules."""
        answers = [rule._cellsMatch(cells, day) for rule in self.rules]
        return [matchAny(each) for each in zip(*answers, strict=True)]

    def validate(self, *held: Any) -> None:
        """Raise a `WriteError` unless the column holds rules and each is valid."""
        validateParts(
            f"The filter on column {self.column}", self.rules, TableFilterRuleBase
        )
        for rule in self.rules:
            rule.validate()


@dataclass(frozen=True, slots=True, init=False)
class TableFilter:
    """Which rows a table shows: its filter columns, how they join, and its state."""

    columns: tuple[TableFilterColumn, ...]
    match: TableFilterMatch = TableFilterMatch.ALL
    isEnabled: bool = True

    def __init__(
        self, columns: Iterable[TableFilterColumn],
        match: TableFilterMatch = TableFilterMatch.ALL, isEnabled: bool = True,
    ) -> None:
        """Hold the filter columns in order, as Numbers' Filter tab lists them."""
        object.__setattr__(self, "columns", tuple(columns))
        object.__setattr__(self, "match", match)
        object.__setattr__(self, "isEnabled", isEnabled)

    def _rowsMatch(
        self, columns: Sequence[Sequence[FilterCell]], day: FilterDay
    ) -> list[Matched]:
        """Return whether each body row shows, given each filter column's body cells."""
        answers = [
            column._cellsMatch(cells, day)
            for column, cells in zip(self.columns, columns, strict=True)
        ]
        join = matchAll if self.match is TableFilterMatch.ALL else matchAny
        return [
            True if not self.isEnabled else join(each)
            for each in zip(*answers, strict=True)
        ]

    def validate(self, *held: Any) -> None:
        """Raise a `WriteError` unless the filter holds columns and each is valid."""
        for name, value, kind in (
            ("match", self.match, TableFilterMatch), ("isEnabled", self.isEnabled, bool)
        ):
            rejection = buildKindRule(name, kind)(value)
            if rejection is not None:
                raise WriteError(rejection)
        validateParts("A filter", self.columns, TableFilterColumn)
        for column in self.columns:
            column.validate()


def matchBodyRows(
    table: Table, tableFilter: TableFilter, day: FilterDay
) -> dict[int, Matched]:
    """Return whether a filter shows each body row, by its number from one.

    Header and footer rows always show, so no filter judges them (`156c`).
    """
    headers = table.headers
    uncalculated = findUncalculatedCells(table)
    rows = range(headers.headerRows + 1, table.rowCount - headers.footerRows + 1)
    columns = [
        [
            readFilterCell(
                table.cells.get(address), address not in uncalculated
            ) for address in (CellAddress(row, number) for row in rows)
        ] for column in tableFilter.columns
        # A column the file does not state holds only rules that match nothing known.
        for number in (toColumnNumber(column.column or "A"),)
    ]
    return dict(zip(rows, tableFilter._rowsMatch(columns, day), strict=True))


__all__ = ["matchBodyRows", "TableFilter", "TableFilterColumn", "TableFilterMatch"]
