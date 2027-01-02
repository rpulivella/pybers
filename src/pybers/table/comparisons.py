# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""How a filter rule judges each kind of value, and the units its operands count."""

from enum import StrEnum


class NumberComparison(StrEnum):
    """How a filter rule judges a number, a currency by its amount."""

    EQUAL_TO = "equal-to"
    NOT_EQUAL_TO = "not-equal-to"
    GREATER_THAN = "greater-than"
    GREATER_THAN_OR_EQUAL_TO = "greater-than-or-equal-to"
    LESS_THAN = "less-than"
    LESS_THAN_OR_EQUAL_TO = "less-than-or-equal-to"
    BETWEEN = "between"
    NOT_BETWEEN = "not-between"
    POSITIVE = "positive"
    NEGATIVE = "negative"
    ABOVE_AVERAGE = "above-average"
    BELOW_AVERAGE = "below-average"
    TOP = "top"
    BOTTOM = "bottom"


class TextComparison(StrEnum):
    """How a filter rule judges a value's text, ignoring case."""

    IS = "is"
    IS_NOT = "is-not"
    STARTS_WITH = "starts-with"
    NOT_STARTS_WITH = "not-starts-with"
    ENDS_WITH = "ends-with"
    NOT_ENDS_WITH = "not-ends-with"
    CONTAINS = "contains"
    NOT_CONTAINS = "not-contains"


class DateTimeComparison(StrEnum):
    """How a filter rule judges a date, by a date given or by its distance from today.

    The last seven count from today, so what they match changes with the day.
    """

    ON = "on"
    BEFORE = "before"
    AFTER = "after"
    BETWEEN = "between"
    TODAY = "today"
    YESTERDAY = "yesterday"
    TOMORROW = "tomorrow"
    IN_THIS = "in-this"
    IN_NEXT = "in-next"
    IN_LAST = "in-last"
    ON_RELATIVE = "on-relative"
    BEFORE_RELATIVE = "before-relative"
    AFTER_RELATIVE = "after-relative"
    BETWEEN_RELATIVE = "between-relative"


class DurationComparison(StrEnum):
    """How a filter rule judges a duration."""

    EQUAL_TO = "equal-to"
    NOT_EQUAL_TO = "not-equal-to"
    GREATER_THAN = "greater-than"
    GREATER_THAN_OR_EQUAL_TO = "greater-than-or-equal-to"
    LESS_THAN = "less-than"
    LESS_THAN_OR_EQUAL_TO = "less-than-or-equal-to"
    BETWEEN = "between"
    NOT_BETWEEN = "not-between"
    ABOVE_AVERAGE = "above-average"
    BELOW_AVERAGE = "below-average"
    TOP = "top"
    BOTTOM = "bottom"


class CellComparison(StrEnum):
    """How a filter rule judges a cell of any kind."""

    BLANK = "blank"
    NOT_BLANK = "not-blank"
    UNIQUE = "unique"
    DUPLICATE = "duplicate"
    DISTINCT = "distinct"
    CHECKED = "checked"
    NOT_CHECKED = "not-checked"
    TRUE = "true"
    FALSE = "false"


class TableFilterRankUnit(StrEnum):
    """What a top or bottom rule counts."""

    VALUES = "values"
    PERCENT = "percent"


class TableFilterDateUnit(StrEnum):
    """The unit of time a date rule counts from today."""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"


__all__ = [
    "CellComparison", "DateTimeComparison", "DurationComparison", "NumberComparison",
    "TableFilterDateUnit", "TableFilterRankUnit", "TextComparison",
]
