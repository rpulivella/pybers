# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What a filter reads of each cell, and the day it reads it on.

A text rule searches a value as Numbers writes it in a formula, `=""&B1`, and not as the
cell shows it, measured in `157b-value-text-saved` and `157c-value-text-de-saved`.
"""

import calendar
import datetime
import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING

from pybers.absence import UNDETERMINED
from pybers.currency import CurrencyAmount
from pybers.format.controls import CellControlCheckbox
from pybers.format.formats import (
    CellFormatAutomatic,
    CellFormatCheckbox,
    CellFormatCurrency,
)
from pybers.table.comparisons import TableFilterDateUnit
from pybers.table.order import CellOrder, CellOrderEmpty

if TYPE_CHECKING:
    from pybers.table.cell import Cell

# A filter's answer about one cell or one row, or none where pybers cannot know it.
type Matched = bool | UNDETERMINED

# The words a language writes a boolean and each unit of a duration with, as measured.
booleanWords: frozendict[str, tuple[str, str]] = frozendict({
    "en": ("FALSE", "TRUE"), "de": ("FALSCH", "WAHR"),
})
durationWords: frozendict[str, tuple[str, ...]] = frozendict({
    "en": ("w", "d", "h", "m", "s", "ms"), "de": ("W", "T", "h", "m", "s", "ms"),
})
millisecondsPerUnit: tuple[int, ...] = (
    604_800_000, 86_400_000, 3_600_000, 60_000, 1000, 1
)
# Numbers writes an earlier date in the Julian calendar.
gregorianStart: datetime.datetime = datetime.datetime(1582, 10, 15)
patternNumber: re.Pattern[str] = re.compile(r"[#0,]+(?:\.(0+))?")


@dataclass(frozen=True, slots=True)
class FilterCell:
    """One cell as a filter reads it: how it compares, its text, and its control."""

    order: CellOrder | UNDETERMINED
    text: str | UNDETERMINED
    isCheckbox: bool = False


emptyFilterCell: FilterCell = FilterCell(CellOrderEmpty(), "")


@dataclass(frozen=True, slots=True)
class FilterDay:
    """The day a filter's relative dates count from, and the weekday a week starts on.

    `weekStart` counts from Monday as 0, and is measured for `en_US` alone.
    """

    today: datetime.date
    weekStart: int | UNDETERMINED = UNDETERMINED

    def unitShift(self, unit: TableFilterDateUnit, count: int) -> datetime.datetime:
        """Return the start of the day a number of units from today."""
        start = datetime.datetime.combine(self.today, datetime.time())
        if unit is TableFilterDateUnit.DAY:
            return start + datetime.timedelta(days=count)
        if unit is TableFilterDateUnit.WEEK:
            return start + datetime.timedelta(weeks=count)
        months = count * monthsPerUnit[unit]
        year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
        # A day the month lacks becomes its last, as Numbers' EDATE gives it.
        last = calendar.monthrange(year, month + 1)[1]
        return start.replace(year=year, month=month + 1, day=min(start.day, last))

    def unitSpanFind(
        self, unit: TableFilterDateUnit
    ) -> tuple[datetime.datetime, datetime.datetime] | UNDETERMINED:
        """Return the start of the unit holding today, and the start of the next."""
        today = self.unitShift(TableFilterDateUnit.DAY, 0)
        if unit is TableFilterDateUnit.DAY:
            return today, today + datetime.timedelta(days=1)
        if unit is TableFilterDateUnit.WEEK:
            if self.weekStart is UNDETERMINED:
                return UNDETERMINED
            past = (today.weekday() - self.weekStart) % 7
            start = today - datetime.timedelta(days=past)
            return start, start + datetime.timedelta(weeks=1)
        length = monthsPerUnit[unit]
        start = today.replace(month=(today.month - 1) // length * length + 1, day=1)
        return start, FilterDay(start.date()).unitShift(unit, 1)


monthsPerUnit: frozendict[TableFilterDateUnit, int] = frozendict({
    TableFilterDateUnit.MONTH: 1, TableFilterDateUnit.QUARTER: 3,
    TableFilterDateUnit.YEAR: 12,
})


def matchAny(matched: Iterable[Matched]) -> Matched:
    """Return whether any answer is true, unknown where only an unknown one could be."""
    answers = list(matched)
    if any(each is True for each in answers):
        return True
    return UNDETERMINED if any(each is UNDETERMINED for each in answers) else False


def matchAll(matched: Iterable[Matched]) -> Matched:
    """Return whether every answer is true, unknown where no other is false."""
    answers = list(matched)
    if any(each is False for each in answers):
        return False
    return UNDETERMINED if any(each is UNDETERMINED for each in answers) else True


def formatJoinedText(cell: Cell) -> str | UNDETERMINED:
    """Return a cell's value as a formula joins it to text, in its document's locale.

    Measured under its kind's Automatic format, and for a currency and a checkbox. Any
    other chosen format, and a word of a language not measured, is `UNDETERMINED`.
    """
    from pybers.document.locale import fallbackLocale, findLocaleSymbols

    value = cell.value
    if isinstance(value, str):
        return value
    if value is None:
        return "" if cell.order == CellOrderEmpty() else UNDETERMINED
    shown = cell.presentation.format
    if shown is not None and not isinstance(
        shown, CellFormatAutomatic | CellFormatCheckbox | CellFormatCurrency
    ):
        return UNDETERMINED
    document = None if cell.table is None else cell.table.document
    locale = (None if document is None else document.localeIdentifier) or fallbackLocale
    language = locale.partition("_")[0]
    symbols = findLocaleSymbols(locale)
    decimal = str(symbols["decimal_separator"])
    match value:
        case bool():
            words = booleanWords.get(language)
            return UNDETERMINED if words is None else words[value]
        case Decimal():
            return f"{value.normalize():f}".replace(".", decimal)
        case CurrencyAmount():
            symbol = None if document is None else document.currencySymbolFind(
                value.currency
            )
            return formatJoinedCurrency(
                value, symbol or value.currency, str(symbols["currency_pattern"]),
                str(symbols["currency_decimal_separator"]),
            )
        case datetime.datetime():
            if value < gregorianStart:
                return UNDETERMINED
            hasTime = value.hour or value.minute
            return value.isoformat(" ", "minutes") if hasTime else str(value.date())
        case datetime.timedelta():
            units = durationWords.get(language)
            return UNDETERMINED if units is None else formatJoinedDuration(value, units)


def formatJoinedCurrency(
    value: CurrencyAmount, symbol: str, pattern: str, decimal: str
) -> str:
    """Return an amount by its locale's pattern, two decimals and no grouping."""
    positive, _, negative = pattern.partition(";")
    amount = abs(value.amount).quantize(Decimal("0.01"), ROUND_HALF_UP)
    shown = f"{amount:f}".replace(".", decimal)
    if value.amount < 0:
        positive = negative or f"-{positive}"
    return patternNumber.sub(shown, positive, count=1).replace("¤", symbol)


def formatJoinedDuration(value: datetime.timedelta, units: tuple[str, ...]) -> str:
    """Return a duration in every unit it fills, `1w 2d`, or `0w` for none."""
    rest = abs(value) // datetime.timedelta(milliseconds=1)
    parts = []
    for unit, length in zip(units, millisecondsPerUnit, strict=True):
        count, rest = divmod(rest, length)
        if count:
            parts.append(f"{count}{unit}")
    sign = "-" if value < datetime.timedelta(0) else ""
    return sign + " ".join(parts) if parts else f"0{units[0]}"


def readFilterCell(cell: Cell | None, isCalculated: bool) -> FilterCell:
    """Return a cell as a filter reads it, a position holding none being empty."""
    if cell is None:
        return emptyFilterCell
    if not isCalculated:
        return FilterCell(UNDETERMINED, UNDETERMINED)
    return FilterCell(
        cell.order, formatJoinedText(cell),
        isinstance(cell.presentation.control, CellControlCheckbox),
    )


__all__ = [
    "FilterCell", "FilterDay", "Matched", "matchAll", "matchAny", "readFilterCell",
]
