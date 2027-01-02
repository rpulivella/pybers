# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table's filter as its file holds it, each rule a predicate type and its values.

Every predicate type, qualifier and argument here was measured in `152` and `154`
(findings-03-structure.md). A rule holding anything else is kept as unknown, never
approximated.

Private. Part of the table feature's archive half.
"""

import datetime
from decimal import Decimal
from itertools import pairwise
from typing import Any

from pybers._generated import TSTArchives_pb2 as tst
from pybers._persistence.cells import appleEpoch
from pybers._persistence.decimal128 import Decimal128
from pybers._persistence.index import ArchiveIndex
from pybers.addressing.reference import firstColumn
from pybers.errors import PybersError, composeFault
from pybers.table.comparisons import (
    CellComparison,
    DateTimeComparison,
    DurationComparison,
    NumberComparison,
    TableFilterDateUnit,
    TableFilterRankUnit,
    TextComparison,
)
from pybers.table.filterrules import (
    TableFilterRule,
    TableFilterRuleCell,
    TableFilterRuleDateTime,
    TableFilterRuleDuration,
    TableFilterRuleNumber,
    TableFilterRuleText,
    TableFilterRuleUnknown,
)
from pybers.table.filters import (
    TableFilter,
    TableFilterColumn,
    TableFilterMatch,
)

type FilterComparison = (
    NumberComparison | TextComparison | DateTimeComparison | DurationComparison
    | CellComparison
)
type FilterArgument = Decimal | str | datetime.datetime | datetime.timedelta

predicateComparisons: frozendict[int, FilterComparison] = frozendict({
    5: NumberComparison.EQUAL_TO, 6: NumberComparison.NOT_EQUAL_TO,
    7: NumberComparison.GREATER_THAN, 8: NumberComparison.GREATER_THAN_OR_EQUAL_TO,
    9: NumberComparison.LESS_THAN, 10: NumberComparison.LESS_THAN_OR_EQUAL_TO,
    11: NumberComparison.ABOVE_AVERAGE, 12: NumberComparison.BELOW_AVERAGE,
    13: NumberComparison.BETWEEN, 32: NumberComparison.NOT_BETWEEN,
    30: NumberComparison.TOP, 31: NumberComparison.BOTTOM,
    57: NumberComparison.POSITIVE, 58: NumberComparison.NEGATIVE,
    36: TextComparison.IS, 37: TextComparison.IS_NOT,
    1: TextComparison.STARTS_WITH, 61: TextComparison.NOT_STARTS_WITH,
    2: TextComparison.ENDS_WITH, 62: TextComparison.NOT_ENDS_WITH,
    3: TextComparison.CONTAINS, 4: TextComparison.NOT_CONTAINS,
    20: DateTimeComparison.ON, 21: DateTimeComparison.BEFORE,
    22: DateTimeComparison.AFTER, 23: DateTimeComparison.BETWEEN,
    17: DateTimeComparison.TODAY, 18: DateTimeComparison.YESTERDAY,
    19: DateTimeComparison.TOMORROW, 33: DateTimeComparison.IN_THIS,
    24: DateTimeComparison.IN_NEXT, 25: DateTimeComparison.IN_LAST,
    26: DateTimeComparison.ON_RELATIVE, 27: DateTimeComparison.BEFORE_RELATIVE,
    28: DateTimeComparison.AFTER_RELATIVE, 29: DateTimeComparison.BETWEEN_RELATIVE,
    38: DurationComparison.EQUAL_TO, 39: DurationComparison.NOT_EQUAL_TO,
    40: DurationComparison.GREATER_THAN,
    41: DurationComparison.GREATER_THAN_OR_EQUAL_TO,
    42: DurationComparison.LESS_THAN, 43: DurationComparison.LESS_THAN_OR_EQUAL_TO,
    44: DurationComparison.BETWEEN, 45: DurationComparison.NOT_BETWEEN,
    46: DurationComparison.ABOVE_AVERAGE, 47: DurationComparison.BELOW_AVERAGE,
    48: DurationComparison.TOP, 49: DurationComparison.BOTTOM,
    34: CellComparison.BLANK, 35: CellComparison.NOT_BLANK,
    16: CellComparison.UNIQUE, 15: CellComparison.DUPLICATE,
    52: CellComparison.DISTINCT, 55: CellComparison.CHECKED,
    56: CellComparison.NOT_CHECKED, 59: CellComparison.TRUE, 60: CellComparison.FALSE,
})
rankUnits: frozendict[int, TableFilterRankUnit] = frozendict({
    9: TableFilterRankUnit.PERCENT, 10: TableFilterRankUnit.VALUES,
})
dateUnits: frozendict[int, TableFilterDateUnit] = frozendict({
    2: TableFilterDateUnit.DAY, 3: TableFilterDateUnit.WEEK,
    4: TableFilterDateUnit.MONTH, 8: TableFilterDateUnit.QUARTER,
    5: TableFilterDateUnit.YEAR,
})
# The sign a relative date's count takes, `ago` or `from now`.
dateDirections: frozendict[int, int] = frozendict({6: -1, 7: 1})
# A rule stores its column counted from column B, as `152b` measures in A, B and D.
filterColumnBase: int = firstColumn + 1

noArgument: int = 0
numberArgument: int = 1
dateArgument: int = 2
textArgument: int = 3
cellArgument: int = 4
durationArgument: int = 5


class FilterRuleError(PybersError, RuntimeError):
    """Something a rule holds that no measurement explains, so it reads as unknown."""


def readArgument(argument: tst.FormulaPredArgArchive) -> FilterArgument | None:
    """Return the value a rule compares with, or None where it holds none."""
    held = argument.arg_value
    if argument.arg_type == noArgument:
        return None
    if argument.arg_type == numberArgument and held.HasField("decimal_low"):
        return Decimal128.fromHalves(held.decimal_low, held.decimal_high).value
    if argument.arg_type == dateArgument and held.HasField("date_value"):
        return appleEpoch + datetime.timedelta(seconds=held.date_value)
    if argument.arg_type == textArgument and held.HasField("string_value"):
        return held.string_value
    if argument.arg_type == durationArgument and held.HasField("duration_timeinterval"):
        return datetime.timedelta(seconds=held.duration_timeinterval)
    raise FilterRuleError(composeFault(
        f"A filter value of type {argument.arg_type}", "is not recognized"
    ))


def readUnit[Unit](units: frozendict[int, Unit], qualifier: int) -> Unit | None:
    """Return the unit a qualifier states, or None for a rule taking none."""
    if qualifier == 0:
        return None
    if qualifier not in units:
        raise FilterRuleError(composeFault(
            f"The filter unit {qualifier}", "is not recognized"
        ))
    return units[qualifier]


def buildRule(predicate: tst.FormulaPredicateArchive) -> TableFilterRule:
    """Return the rule a predicate states, raising where any part is unmeasured."""
    comparison = predicateComparisons.get(predicate.predicate_type)
    operands = [
        operand for argument in (predicate.param_value1, predicate.param_value2)
        if (operand := readArgument(argument)) is not None
    ]
    # `readRule` judges what the rule was given, since a file can hold any operand.
    stated: Any = operands
    match comparison:
        case NumberComparison():
            return TableFilterRuleNumber(
                comparison, stated, readUnit(rankUnits, predicate.qualifier1)
            )
        case DurationComparison():
            return TableFilterRuleDuration(
                comparison, stated, readUnit(rankUnits, predicate.qualifier1)
            )
        case TextComparison():
            return TableFilterRuleText(comparison, stated)
        case DateTimeComparison():
            sign = readUnit(dateDirections, predicate.qualifier2) or 1
            signed = [
                each * sign if isinstance(each, Decimal) else each for each in stated
            ]
            return TableFilterRuleDateTime(
                comparison, signed, readUnit(dateUnits, predicate.qualifier1)
            )
        case CellComparison():
            return TableFilterRuleCell(comparison)
        case None:
            raise FilterRuleError(composeFault(
                f"The filter rule {predicate.predicate_type}", "is not recognized"
            ))


def readRule(predicate: tst.FormulaPredicateArchive) -> TableFilterRule:
    """Return the rule a predicate states, unknown where pybers does not follow it."""
    try:
        rule = buildRule(predicate)
    except FilterRuleError:
        return TableFilterRuleUnknown(predicate.predicate_type)
    if rule.rejectionFind() is not None:
        return TableFilterRuleUnknown(predicate.predicate_type)
    return rule


def readRuleColumn(predicate: tst.FormulaPredicateArchive) -> int | None:
    """Return the number of the column a rule judges, or None where it states none."""
    subject = predicate.param_value0
    if subject.arg_type != cellArgument:
        return None
    return filterColumnBase + int(subject.relative_cell_ref.relative_column_offset)


def readFilterColumns(stored: tst.FilterSetArchive) -> list[TableFilterColumn]:
    """Return a stored filter's columns, a rule no measurement explains kept as unknown.

    `filter_offsets` holds where each column's rules start, then how many there are.
    """
    if not stored.filter_rules:
        return [
            TableFilterColumn(
                None, [TableFilterRuleUnknown(each.predicate.predicate_type)]
            )
            for each in stored.filter_rules_prepivot
        ]
    predicates = [each.predicate for each in stored.filter_rules]
    groups = [
        predicates[start:end] for start, end in pairwise(stored.filter_offsets)
        if end > start
    ]
    if sum(map(len, groups)) != len(predicates):
        groups = [[each] for each in predicates]
    return [
        TableFilterColumn(readRuleColumn(group[0]), map(readRule, group))
        for group in groups
    ]


def readTableFilter(
    index: ArchiveIndex, model: tst.TableModelArchive
) -> TableFilter | None:
    """Return the filter on a table's rows, or None where it holds no rule."""
    for states in model.hidden_states_owner.hidden_states:
        extent = states.row_hidden_state_extent
        if not extent.HasField("filter_set"):
            continue
        stored = index.resolve(extent.filter_set, tst.FilterSetArchive)
        columns = readFilterColumns(stored)
        if columns:
            joined = stored.type == tst.FilterSetArchive.FilterSetArchiveTypeAny
            return TableFilter(
                columns, TableFilterMatch.ANY if joined else TableFilterMatch.ALL,
                stored.is_enabled,
            )
    return None


__all__ = ["readTableFilter"]
