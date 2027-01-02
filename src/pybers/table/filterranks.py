# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The filter comparisons a whole column decides: its average, and its top and bottom.

Numbers finds one threshold for the column and compares each value with it. A column
mixing numbers, durations and dates has none, and then every row shows (`154b`).
"""

import datetime
import operator
from collections.abc import Sequence
from decimal import Decimal, localcontext
from enum import StrEnum

from pybers.absence import UNDETERMINED
from pybers.table.comparisons import (
    DurationComparison,
    NumberComparison,
    TableFilterRankUnit,
)
from pybers.table.filtercells import Matched
from pybers.table.order import (
    CellOrder,
    CellOrderDateTime,
    CellOrderDuration,
    CellOrderNumber,
)
from pybers.table.values import decimal128Context

type Measured = CellOrderNumber | CellOrderDuration

averageComparisons: frozenset[StrEnum] = frozenset({
    NumberComparison.ABOVE_AVERAGE, NumberComparison.BELOW_AVERAGE,
    DurationComparison.ABOVE_AVERAGE, DurationComparison.BELOW_AVERAGE,
})
rankComparisons: frozenset[StrEnum] = frozenset({
    NumberComparison.TOP, NumberComparison.BOTTOM,
    DurationComparison.TOP, DurationComparison.BOTTOM,
})
# The comparisons that keep the greater values, where the others keep the lesser.
greaterComparisons: frozenset[StrEnum] = frozenset({
    NumberComparison.ABOVE_AVERAGE, NumberComparison.TOP,
    DurationComparison.ABOVE_AVERAGE, DurationComparison.TOP,
})


def findAverage(held: Sequence[Measured]) -> Measured:
    """Return the mean of a column's numbers, or of its durations."""
    numbers = [each.value for each in held if isinstance(each, CellOrderNumber)]
    if numbers:
        with localcontext(decimal128Context):
            return CellOrderNumber(sum(numbers, Decimal(0)) / len(numbers))
    durations = [each.value for each in held if isinstance(each, CellOrderDuration)]
    return CellOrderDuration(sum(durations, datetime.timedelta()) / len(durations))


def countRanked(count: Decimal, unit: TableFilterRankUnit, held: int) -> int:
    """Return how many values a rank keeps, a percentage rounded down."""
    kept = held * count / 100 if unit is TableFilterRankUnit.PERCENT else count
    return min(int(kept), held)


def matchThreshold(
    orders: Sequence[CellOrder | UNDETERMINED], kind: type[Measured],
    comparison: NumberComparison | DurationComparison,
    count: Decimal | None, unit: TableFilterRankUnit | None,
) -> list[Matched]:
    """Return whether each value passes the threshold its whole column decides.

    One value not yet known leaves every answer unknown, and a tie with the last value
    a rank keeps is kept with it.
    """
    known = [each for each in orders if each is not UNDETERMINED]
    if len(known) < len(orders):
        return [UNDETERMINED] * len(orders)
    held = [each for each in known if isinstance(each, kind)]
    kinds = {
        each.orderKind for each in known if isinstance(
            each, CellOrderNumber | CellOrderDuration | CellOrderDateTime
        )
    }
    if not held or len(kinds) > 1:
        return [True] * len(orders)
    isGreater = comparison in greaterComparisons
    if count is None or unit is None:
        threshold: Measured = findAverage(held)
        passes = operator.gt if isGreater else operator.lt
    else:
        kept = countRanked(count, unit, len(held))
        if not kept:
            return [False] * len(orders)
        threshold = sorted(held, reverse=isGreater)[kept - 1]
        passes = operator.ge if isGreater else operator.le
    return [isinstance(each, kind) and passes(each, threshold) for each in known]


__all__ = ["averageComparisons", "matchThreshold", "rankComparisons"]
