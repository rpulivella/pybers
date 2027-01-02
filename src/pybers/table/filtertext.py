# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table's filter as text, in declarations, as a table's style is written.

`B: number less-than 5, number greater-than 15` is one filter column. A comma joins the
rules a cell may match any of, as one joins CSS selectors.
"""

from decimal import Decimal

from pybers.drawable.text import unknownKeyword
from pybers.format.text import formatBoolean
from pybers.richtext.slices import formatSliceText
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
)
from pybers.table.inference import formatCellValue


def formatFilterRule(rule: TableFilterRule) -> str:
    """Return a rule as its kind, comparison, operands and unit, `number top 3 values`.

    Text is quoted, and so is a date, whose text holds a space.
    """
    words = [str(rule.ruleKind)]
    match rule:
        case TableFilterRuleUnknown():
            return f"{rule.ruleKind} {rule.predicateType}"
        case TableFilterRuleCell():
            words.append(str(rule.comparison))
        case TableFilterRuleText():
            words += [str(rule.comparison), *map(formatSliceText, rule.operands)]
        case (
            TableFilterRuleNumber() | TableFilterRuleDateTime()
            | TableFilterRuleDuration()
        ):
            words.append(str(rule.comparison))
            words += [
                formatCellValue(each) if isinstance(each, Decimal)
                else formatSliceText(formatCellValue(each)) for each in rule.operands
            ]
            if rule.unit is not None:
                words.append(str(rule.unit))
    return " ".join(words)


def formatTableFilter(tableFilter: TableFilter) -> list[str]:
    """Return a filter as lines of declarations, `match: all; enabled: true` first.

    Each line after it is one filter column, in the filter's order.
    """
    return [
        "; ".join((
            f"match: {tableFilter.match}",
            f"enabled: {formatBoolean(tableFilter.isEnabled)}",
        )),
        *(
            f"{column.column or unknownKeyword}: "
            + ", ".join(map(formatFilterRule, column.rules))
            for column in tableFilter.columns
        ),
    ]


__all__ = ["formatTableFilter"]
