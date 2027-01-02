# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table's filter: which of its rows show, by rules on the values its columns hold.

A filter belongs to its table, not to a style, a cell or a range. It holds a group of
rules for each column it judges, and a row matches a column when its cell matches any of
that column's rules. `match` then joins the columns. Measured in `152` and `154`
(findings-03-structure.md).
"""

import datetime
from abc import ABC
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any, ClassVar, final, override

from pybers._family import FamilyMember, validateFamily
from pybers.addressing.reference import toColumnLetter, toColumnNumber
from pybers.errors import Message, WriteError, composeRejection, nothingWritten
from pybers.validation import (
    Validated,
    ValueRule,
    buildKindRule,
    buildNumberRule,
    findNoRejection,
)


class TableFilterMatch(StrEnum):
    """Whether a row must match all of a filter's columns or any of them."""

    ALL = "all"
    ANY = "any"


class TableFilterRuleKind(StrEnum):
    """The kind of value a filter rule judges."""

    NUMBER = "number"
    TEXT = "text"
    DATE_TIME = "date-time"
    DURATION = "duration"
    CELL = "cell"
    UNKNOWN = "unknown"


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


# The rule for each operand a comparison takes, in order.
type OperandRules = Mapping[StrEnum, tuple[ValueRule, ...]]

numberOperand: ValueRule = buildNumberRule("filter operand")
countOperand: ValueRule = buildNumberRule("filter operand", Decimal(0))
textOperand: ValueRule = buildKindRule("filter operand", str)
dateOperand: ValueRule = buildKindRule("filter operand", datetime.datetime)
durationOperand: ValueRule = buildKindRule("filter operand", datetime.timedelta)


def formatOperandCount(count: int) -> str:
    """Return how many operands a rule takes, in words."""
    return "one operand" if count == 1 else "two operands"


class TableFilterRuleBase(FamilyMember, Validated, ABC):
    """One comparison a filter makes with a cell, and its operands."""

    __slots__ = ()
    ruleKind: ClassVar[TableFilterRuleKind]
    operandRules: ClassVar[OperandRules] = frozendict()
    # The comparisons whose operands count something, which a unit states.
    unitComparisons: ClassVar[frozenset[StrEnum]] = frozenset()

    @override
    def rejectionFind(self, *held: Any) -> Message | None:
        """Return why a field is rejected, or does not suit the rule's comparison."""
        rejection = Validated.rejectionFind(self, *held)
        if rejection is not None or "comparison" not in self.rules:
            return rejection
        comparison: StrEnum | None = getattr(self, "comparison", None)
        if comparison is None:
            return composeRejection(
                f"A {self.ruleKind} rule", "is missing its comparison",
                "Provide a comparison",
            )
        place = f"The {self.ruleKind} rule `{comparison}`"
        return findOperandsRejection(
            place, getattr(self, "operands", ()), self.operandRules[comparison]
        ) or findUnitRejection(
            place, getattr(self, "unit", None), comparison in self.unitComparisons
        )


def findOperandsRejection(
    place: str, operands: tuple[object, ...], operandRules: tuple[ValueRule, ...]
) -> Message | None:
    """Return why a comparison cannot take the operands given, or None."""
    if len(operands) < len(operandRules):
        return composeRejection(
            place, "is missing an operand",
            f"Provide {formatOperandCount(len(operandRules))}",
        )
    if operands and not operandRules:
        return composeRejection(
            place, "does not require an operand", "Remove the operand"
        )
    if len(operands) > len(operandRules):
        allowed = formatOperandCount(len(operandRules))
        return composeRejection(
            place, f"requires only {allowed}", f"Provide {allowed}"
        )
    return next((
        rejection for operand, rule in zip(operands, operandRules, strict=True)
        if (rejection := rule(operand)) is not None
    ), None)


def findUnitRejection(
    place: str, unit: StrEnum | None, needed: bool
) -> Message | None:
    """Return why a comparison needs a unit it lacks, or holds one it does not."""
    if (unit is not None) is needed:
        return None
    if needed:
        return composeRejection(place, "is missing its `unit`", "Provide `unit`")
    return composeRejection(place, "does not require `unit`", "Remove `unit`")


def toOperands(given: object) -> tuple[Any, ...]:
    """Return operands as a rule holds them, one given alone included.

    An int becomes the `Decimal` a cell would hold.
    """
    operands = tuple(given) if isinstance(given, tuple | list) else (given,)
    return tuple(
        Decimal(each) if isinstance(each, int) and not isinstance(each, bool) else each
        for each in operands
    )


@final
@dataclass(frozen=True, slots=True, init=False)
class TableFilterRuleNumber(TableFilterRuleBase):
    """A rule on a number, such as `GREATER_THAN` 15, or `TOP` 3 `VALUES`."""

    ruleKind: ClassVar[TableFilterRuleKind] = TableFilterRuleKind.NUMBER

    comparison: NumberComparison
    operands: tuple[Decimal, ...] = ()
    unit: TableFilterRankUnit | None = None

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "comparison": buildKindRule("comparison", NumberComparison),
        # Judged by the comparison, which decides how many it takes and of what.
        "operands": findNoRejection,
        "unit": buildKindRule("filter unit", TableFilterRankUnit),
    })
    operandRules: ClassVar[OperandRules] = frozendict({
        **dict.fromkeys(NumberComparison, (numberOperand,)),
        NumberComparison.BETWEEN: (numberOperand, numberOperand),
        NumberComparison.NOT_BETWEEN: (numberOperand, numberOperand),
        NumberComparison.POSITIVE: (),
        NumberComparison.NEGATIVE: (),
        NumberComparison.ABOVE_AVERAGE: (),
        NumberComparison.BELOW_AVERAGE: (),
        NumberComparison.TOP: (countOperand,),
        NumberComparison.BOTTOM: (countOperand,),
    })
    unitComparisons: ClassVar[frozenset[StrEnum]] = frozenset({
        NumberComparison.TOP, NumberComparison.BOTTOM,
    })

    def __init__(
        self, comparison: NumberComparison,
        operands: Decimal | int | Sequence[Decimal | int] = (),
        unit: TableFilterRankUnit | None = None,
    ) -> None:
        object.__setattr__(self, "comparison", comparison)
        object.__setattr__(self, "operands", toOperands(operands))
        object.__setattr__(self, "unit", unit)


@final
@dataclass(frozen=True, slots=True, init=False)
class TableFilterRuleText(TableFilterRuleBase):
    """A rule on a value's text, such as `CONTAINS` "total"."""

    ruleKind: ClassVar[TableFilterRuleKind] = TableFilterRuleKind.TEXT

    comparison: TextComparison
    operands: tuple[str, ...] = ()

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "comparison": buildKindRule("comparison", TextComparison),
        # Judged by the comparison, which decides how many it takes and of what.
        "operands": findNoRejection,
    })
    operandRules: ClassVar[OperandRules] = frozendict({
        **dict.fromkeys(TextComparison, (textOperand,)),
    })

    def __init__(
        self, comparison: TextComparison,
        operands: str | Sequence[str] = (),
    ) -> None:
        object.__setattr__(self, "comparison", comparison)
        object.__setattr__(self, "operands", toOperands(operands))


@final
@dataclass(frozen=True, slots=True, init=False)
class TableFilterRuleDateTime(TableFilterRuleBase):
    """A rule on a date, given one or counting from today.

    A relative rule counts a time ago as negative and one to come as positive, so
    `BEFORE_RELATIVE` -3 `DAY` is before three days ago.
    """

    ruleKind: ClassVar[TableFilterRuleKind] = TableFilterRuleKind.DATE_TIME

    comparison: DateTimeComparison
    operands: tuple[datetime.datetime | Decimal, ...] = ()
    unit: TableFilterDateUnit | None = None

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "comparison": buildKindRule("comparison", DateTimeComparison),
        # Judged by the comparison, which decides how many it takes and of what.
        "operands": findNoRejection,
        "unit": buildKindRule("filter unit", TableFilterDateUnit),
    })
    operandRules: ClassVar[OperandRules] = frozendict({
        DateTimeComparison.ON: (dateOperand,),
        DateTimeComparison.BEFORE: (dateOperand,),
        DateTimeComparison.AFTER: (dateOperand,),
        DateTimeComparison.BETWEEN: (dateOperand, dateOperand),
        DateTimeComparison.TODAY: (),
        DateTimeComparison.YESTERDAY: (),
        DateTimeComparison.TOMORROW: (),
        DateTimeComparison.IN_THIS: (),
        DateTimeComparison.IN_NEXT: (countOperand,),
        DateTimeComparison.IN_LAST: (countOperand,),
        DateTimeComparison.ON_RELATIVE: (numberOperand,),
        DateTimeComparison.BEFORE_RELATIVE: (numberOperand,),
        DateTimeComparison.AFTER_RELATIVE: (numberOperand,),
        DateTimeComparison.BETWEEN_RELATIVE: (numberOperand, numberOperand),
    })
    unitComparisons: ClassVar[frozenset[StrEnum]] = frozenset({
        DateTimeComparison.IN_THIS,
        DateTimeComparison.IN_NEXT,
        DateTimeComparison.IN_LAST,
        DateTimeComparison.ON_RELATIVE,
        DateTimeComparison.BEFORE_RELATIVE,
        DateTimeComparison.AFTER_RELATIVE,
        DateTimeComparison.BETWEEN_RELATIVE,
    })

    def __init__(
        self, comparison: DateTimeComparison,
        operands: datetime.datetime | Decimal | int
        | Sequence[datetime.datetime | Decimal | int] = (),
        unit: TableFilterDateUnit | None = None,
    ) -> None:
        object.__setattr__(self, "comparison", comparison)
        object.__setattr__(self, "operands", toOperands(operands))
        object.__setattr__(self, "unit", unit)


@final
@dataclass(frozen=True, slots=True, init=False)
class TableFilterRuleDuration(TableFilterRuleBase):
    """A rule on a duration, such as `LESS_THAN` an hour, or `TOP` 3 `VALUES`."""

    ruleKind: ClassVar[TableFilterRuleKind] = TableFilterRuleKind.DURATION

    comparison: DurationComparison
    operands: tuple[datetime.timedelta | Decimal, ...] = ()
    unit: TableFilterRankUnit | None = None

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "comparison": buildKindRule("comparison", DurationComparison),
        # Judged by the comparison, which decides how many it takes and of what.
        "operands": findNoRejection,
        "unit": buildKindRule("filter unit", TableFilterRankUnit),
    })
    operandRules: ClassVar[OperandRules] = frozendict({
        **dict.fromkeys(DurationComparison, (durationOperand,)),
        DurationComparison.BETWEEN: (durationOperand, durationOperand),
        DurationComparison.NOT_BETWEEN: (durationOperand, durationOperand),
        DurationComparison.ABOVE_AVERAGE: (),
        DurationComparison.BELOW_AVERAGE: (),
        DurationComparison.TOP: (countOperand,),
        DurationComparison.BOTTOM: (countOperand,),
    })
    unitComparisons: ClassVar[frozenset[StrEnum]] = frozenset({
        DurationComparison.TOP, DurationComparison.BOTTOM,
    })

    def __init__(
        self, comparison: DurationComparison,
        operands: datetime.timedelta | Decimal | int
        | Sequence[datetime.timedelta | Decimal | int] = (),
        unit: TableFilterRankUnit | None = None,
    ) -> None:
        object.__setattr__(self, "comparison", comparison)
        object.__setattr__(self, "operands", toOperands(operands))
        object.__setattr__(self, "unit", unit)


@final
@dataclass(frozen=True, slots=True)
class TableFilterRuleCell(TableFilterRuleBase):
    """A rule on a cell of any kind, such as `BLANK` or `DUPLICATE`."""

    ruleKind: ClassVar[TableFilterRuleKind] = TableFilterRuleKind.CELL

    comparison: CellComparison

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "comparison": buildKindRule("comparison", CellComparison),
    })
    operandRules: ClassVar[OperandRules] = frozendict(
        dict.fromkeys(CellComparison, ())
    )


@final
@dataclass(frozen=True, slots=True)
class TableFilterRuleUnknown(TableFilterRuleBase):
    """A rule pybers does not recognize, by the predicate type its file states."""

    ruleKind: ClassVar[TableFilterRuleKind] = TableFilterRuleKind.UNKNOWN

    predicateType: int

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "predicateType": findNoRejection,
    })


type TableFilterRule = (
    TableFilterRuleNumber | TableFilterRuleText | TableFilterRuleDateTime
    | TableFilterRuleDuration | TableFilterRuleCell | TableFilterRuleUnknown
)

validateFamily(TableFilterRuleBase, TableFilterRule, "ruleKind")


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


__all__ = [
    "CellComparison",
    "DateTimeComparison",
    "DurationComparison",
    "NumberComparison",
    "TableFilter",
    "TableFilterColumn",
    "TableFilterDateUnit",
    "TableFilterMatch",
    "TableFilterRankUnit",
    "TableFilterRule",
    "TableFilterRuleBase",
    "TableFilterRuleCell",
    "TableFilterRuleDateTime",
    "TableFilterRuleDuration",
    "TableFilterRuleKind",
    "TableFilterRuleNumber",
    "TableFilterRuleText",
    "TableFilterRuleUnknown",
    "TextComparison",
]
