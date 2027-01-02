# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A filter's rules, one class for each kind of value, each matching cells itself.

A rule states a comparison and the operands it compares a cell with. What each matches
was read from the formula Numbers stores beside the rule and from the rows it hid, in
`152` and `154` (findings-03-structure.md).
"""

import datetime
import operator
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any, ClassVar, final, override

from pybers._family import FamilyMember, validateFamily
from pybers.absence import UNDETERMINED
from pybers.errors import Message, composeRejection
from pybers.table.comparisons import (
    CellComparison,
    DateTimeComparison,
    DurationComparison,
    NumberComparison,
    TableFilterDateUnit,
    TableFilterRankUnit,
    TextComparison,
)
from pybers.table.filtercells import FilterCell, FilterDay, Matched
from pybers.table.filterranks import (
    averageComparisons,
    matchThreshold,
    rankComparisons,
)
from pybers.table.order import (
    CellOrder,
    CellOrderBoolean,
    CellOrderDateTime,
    CellOrderDuration,
    CellOrderEmpty,
    CellOrderNumber,
)
from pybers.validation import (
    Validated,
    ValueRule,
    buildKindRule,
    buildNumberRule,
    findNoRejection,
)


class TableFilterRuleKind(StrEnum):
    """The kind of value a filter rule judges."""

    NUMBER = "number"
    TEXT = "text"
    DATE_TIME = "date-time"
    DURATION = "duration"
    CELL = "cell"
    UNKNOWN = "unknown"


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

    @abstractmethod
    def _cellsMatch(
        self, cells: Sequence[FilterCell], day: FilterDay
    ) -> list[Matched]:
        """Return whether each of a column's body cells matches this rule."""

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


repeatedComparisons: frozenset[StrEnum] = frozenset({
    CellComparison.UNIQUE, CellComparison.DUPLICATE, CellComparison.DISTINCT,
})
orderingOperators: frozendict[StrEnum, Callable[[Any, Any], bool]] = frozendict({
    kind(name): compare for kind in (NumberComparison, DurationComparison)
    for name, compare in (
        ("equal-to", operator.eq), ("greater-than", operator.gt),
        ("greater-than-or-equal-to", operator.ge), ("less-than", operator.lt),
        ("less-than-or-equal-to", operator.le),
    )
})


def isWithinBounds(measure: Any, bounds: Sequence[Any]) -> bool:
    """Report whether a value lies within two bounds, given in either order."""
    return bool(min(bounds) <= measure <= max(bounds))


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

    @override
    def _cellsMatch(
        self, cells: Sequence[FilterCell], day: FilterDay
    ) -> list[Matched]:
        orders = [each.order for each in cells]
        if self.comparison in averageComparisons | rankComparisons:
            return matchThreshold(
                orders, CellOrderNumber, self.comparison,
                self.operands[0] if self.operands else None, self.unit,
            )
        return [
            UNDETERMINED if each is UNDETERMINED else self._orderMatch(each)
            for each in orders
        ]

    def _orderMatch(self, order: CellOrder) -> bool:
        """Report whether one value matches, an empty cell counting as 0.

        Another kind of value passes only a comparison that excludes.
        """
        isNumber = isinstance(order, CellOrderNumber)
        number = (
            order.value if isinstance(order, CellOrderNumber)
            else Decimal(0) if isinstance(order, CellOrderEmpty) else None
        )
        match self.comparison:
            case NumberComparison.POSITIVE:
                return isNumber and number is not None and number > 0
            case NumberComparison.NEGATIVE:
                return isNumber and number is not None and number < 0
            case NumberComparison.NOT_EQUAL_TO:
                return number is None or number != self.operands[0]
            case NumberComparison.NOT_BETWEEN:
                return number is None or not isWithinBounds(number, self.operands)
            case NumberComparison.BETWEEN:
                return number is not None and isWithinBounds(number, self.operands)
            case _:
                return number is not None and orderingOperators[self.comparison](
                    number, self.operands[0]
                )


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

    @override
    def _cellsMatch(
        self, cells: Sequence[FilterCell], day: FilterDay
    ) -> list[Matched]:
        return [
            UNDETERMINED if each.text is UNDETERMINED else self._textMatch(each.text)
            for each in cells
        ]

    def _textMatch(self, text: str) -> bool:
        """Report whether a value's text matches, whatever its case."""
        held, wanted = text.casefold(), self.operands[0].casefold()
        match self.comparison:
            case TextComparison.IS:
                return held == wanted
            case TextComparison.IS_NOT:
                return held != wanted
            case TextComparison.STARTS_WITH:
                return held.startswith(wanted)
            case TextComparison.NOT_STARTS_WITH:
                return not held.startswith(wanted)
            case TextComparison.ENDS_WITH:
                return held.endswith(wanted)
            case TextComparison.NOT_ENDS_WITH:
                return not held.endswith(wanted)
            case TextComparison.CONTAINS:
                return wanted in held
            case TextComparison.NOT_CONTAINS:
                return wanted not in held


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

    @override
    def _cellsMatch(
        self, cells: Sequence[FilterCell], day: FilterDay
    ) -> list[Matched]:
        span = self._spanFind(day)
        return [
            UNDETERMINED if each.order is UNDETERMINED or span is UNDETERMINED
            else isinstance(each.order, CellOrderDateTime)
            and span[0] <= each.order.value < span[1]
            for each in cells
        ]

    def _spanFind(
        self, day: FilterDay
    ) -> tuple[datetime.datetime, datetime.datetime] | UNDETERMINED:
        """Return the first moment a date matches, and the first after it that does not.

        A rule on a day takes the whole of it, so the span ends as the next day starts.
        """
        oneDay = datetime.timedelta(days=1)
        today = day.unitShift(TableFilterDateUnit.DAY, 0)
        comparison = self.comparison
        named = {
            DateTimeComparison.TODAY: 0, DateTimeComparison.YESTERDAY: -1,
            DateTimeComparison.TOMORROW: 1,
        }
        if comparison in named:
            start = today + named[comparison] * oneDay
            return start, start + oneDay
        if comparison is DateTimeComparison.IN_THIS:
            assert self.unit is not None
            return day.unitSpanFind(self.unit)
        sign = -1 if comparison is DateTimeComparison.IN_LAST else 1
        dates = [
            each if isinstance(each, datetime.datetime)
            else day.unitShift(self.unit or TableFilterDateUnit.DAY, sign * int(each))
            for each in self.operands
        ]
        first, last = min(dates), max(dates)
        match comparison:
            case DateTimeComparison.IN_NEXT:
                return today, last + oneDay
            case DateTimeComparison.IN_LAST:
                return first, today + oneDay
            case DateTimeComparison.BEFORE | DateTimeComparison.BEFORE_RELATIVE:
                return datetime.datetime.min, first
            case DateTimeComparison.AFTER | DateTimeComparison.AFTER_RELATIVE:
                return last + oneDay, datetime.datetime.max
            case _:
                return first, last + oneDay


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

    @override
    def _cellsMatch(
        self, cells: Sequence[FilterCell], day: FilterDay
    ) -> list[Matched]:
        orders = [each.order for each in cells]
        if self.comparison in averageComparisons | rankComparisons:
            count = self.operands[0] if self.operands else None
            return matchThreshold(
                orders, CellOrderDuration, self.comparison,
                count if isinstance(count, Decimal) else None, self.unit,
            )
        return [
            UNDETERMINED if each is UNDETERMINED
            else isinstance(each, CellOrderDuration) and self._durationMatch(each.value)
            for each in orders
        ]

    def _durationMatch(self, duration: datetime.timedelta) -> bool:
        """Report whether one duration matches."""
        match self.comparison:
            case DurationComparison.NOT_EQUAL_TO:
                return duration != self.operands[0]
            case DurationComparison.BETWEEN:
                return isWithinBounds(duration, self.operands)
            case DurationComparison.NOT_BETWEEN:
                return not isWithinBounds(duration, self.operands)
            case _:
                return orderingOperators[self.comparison](duration, self.operands[0])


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

    @override
    def _cellsMatch(
        self, cells: Sequence[FilterCell], day: FilterDay
    ) -> list[Matched]:
        if self.comparison in repeatedComparisons:
            return self._repeatedMatch(cells)
        return [
            UNDETERMINED if each.order is UNDETERMINED
            else self._orderMatch(each.order, each.isCheckbox) for each in cells
        ]

    def _orderMatch(self, order: CellOrder, isCheckbox: bool) -> bool:
        """Report whether one cell matches by what it holds alone."""
        isEmpty = isinstance(order, CellOrderEmpty)
        boolean = order.value if isinstance(order, CellOrderBoolean) else None
        match self.comparison:
            case CellComparison.BLANK:
                return isEmpty
            case CellComparison.NOT_BLANK:
                return not isEmpty
            case CellComparison.CHECKED:
                return isCheckbox and boolean is True
            case CellComparison.NOT_CHECKED:
                return isCheckbox and boolean is False
            case _:
                return boolean is (self.comparison is CellComparison.TRUE)

    def _repeatedMatch(self, cells: Sequence[FilterCell]) -> list[Matched]:
        """Return whether each value repeats in its column, an empty cell never."""
        texts = [each.text for each in cells]
        if any(each is UNDETERMINED for each in texts):
            return [UNDETERMINED] * len(texts)
        counts = Counter(texts)
        seen: set[object] = set()
        matched: list[Matched] = []
        for text in texts:
            matched.append(bool(text) and {
                CellComparison.UNIQUE: counts[text] == 1,
                CellComparison.DUPLICATE: counts[text] > 1,
            }.get(self.comparison, text not in seen))
            seen.add(text)
        return matched


@final
@dataclass(frozen=True, slots=True)
class TableFilterRuleUnknown(TableFilterRuleBase):
    """A rule pybers does not recognize, by the predicate type its file states."""

    ruleKind: ClassVar[TableFilterRuleKind] = TableFilterRuleKind.UNKNOWN

    predicateType: int

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "predicateType": findNoRejection,
    })

    @override
    def _cellsMatch(
        self, cells: Sequence[FilterCell], day: FilterDay
    ) -> list[Matched]:
        return [UNDETERMINED] * len(cells)


type TableFilterRule = (
    TableFilterRuleNumber | TableFilterRuleText | TableFilterRuleDateTime
    | TableFilterRuleDuration | TableFilterRuleCell | TableFilterRuleUnknown
)

validateFamily(TableFilterRuleBase, TableFilterRule, "ruleKind")


__all__ = [
    "TableFilterRule",
    "TableFilterRuleBase",
    "TableFilterRuleCell",
    "TableFilterRuleDateTime",
    "TableFilterRuleDuration",
    "TableFilterRuleKind",
    "TableFilterRuleNumber",
    "TableFilterRuleText",
    "TableFilterRuleUnknown",
]
