# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A cell's value as it compares with any other, so cells of every kind sort together.

Python orders two values of one kind and raises on two kinds, where Numbers places every
value. Each member wraps one kind, and every pair of members compares, in the order
`155b-sort-ascending` measures. Currency is a number here, since Numbers sorts an amount
whatever its currency.
"""

import datetime
import functools
import unicodedata
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any, ClassVar, final, override

from pybers._family import FamilyMember, validateFamily
from pybers.currency import CurrencyAmount
from pybers.table.kinds import CellKind
from pybers.table.values import CellValue


class CellOrderKind(StrEnum):
    """The kinds of value that compare, in the order Numbers sorts them ascending."""

    NUMBER = "number"
    DURATION = "duration"
    DATE_TIME = "date-time"
    TEXT = "text"
    BOOLEAN = "boolean"
    EMPTY = "empty"
    ERROR = "error"


kindRanks: frozendict[CellOrderKind, int] = frozendict({
    kind: rank for rank, kind in enumerate(CellOrderKind)
})


@functools.total_ordering
class CellOrderBase(FamilyMember, ABC):
    """A value that compares with a value of any kind, and never raises."""

    __slots__ = ()
    orderKind: ClassVar[CellOrderKind]

    @property
    @abstractmethod
    def _orderKey(self) -> Any:
        """Return what places this value among others of its own kind."""

    @property
    def _rankedKey(self) -> tuple[int, Any]:
        """Return its kind's rank, then its key, which only an equal rank compares."""
        return kindRanks[self.orderKind], self._orderKey

    @override
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CellOrderBase):
            return NotImplemented
        return self._rankedKey == other._rankedKey

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, CellOrderBase):
            return NotImplemented
        return self._rankedKey < other._rankedKey

    @override
    def __hash__(self) -> int:
        return hash(self._rankedKey)


@final
@dataclass(frozen=True, slots=True, eq=False)
class CellOrderNumber(CellOrderBase):
    """A number, or a currency amount by its number alone."""

    orderKind: ClassVar[CellOrderKind] = CellOrderKind.NUMBER

    value: Decimal

    @property
    @override
    def _orderKey(self) -> Decimal:
        return self.value


@final
@dataclass(frozen=True, slots=True, eq=False)
class CellOrderDuration(CellOrderBase):
    """A duration."""

    orderKind: ClassVar[CellOrderKind] = CellOrderKind.DURATION

    value: datetime.timedelta

    @property
    @override
    def _orderKey(self) -> datetime.timedelta:
        return self.value


@final
@dataclass(frozen=True, slots=True, eq=False)
class CellOrderDateTime(CellOrderBase):
    """A date and time, by its wall-clock time."""

    orderKind: ClassVar[CellOrderKind] = CellOrderKind.DATE_TIME

    value: datetime.datetime

    @property
    @override
    def _orderKey(self) -> datetime.datetime:
        return self.value


# What each kind of character sorts after, measured in `155b`: a space, then `_` and
# `-`, then digits, then letters.
characterRanks: frozendict[str, int] = frozendict({"Z": 0, "P": 1, "S": 2, "N": 3})
letterRank: int = 4
firstPunctuation: str = "_-"


@final
@dataclass(frozen=True, slots=True, eq=False)
class CellOrderText(CellOrderBase):
    """Text, ignoring case, its letters compared before its accents.

    The order is measured for English text alone. Another language can order its
    letters apart, as Swedish places `Ä` after `Z`.
    """

    orderKind: ClassVar[CellOrderKind] = CellOrderKind.TEXT

    value: str

    @property
    @override
    def _orderKey(self) -> tuple[tuple[tuple[int, int, str], ...], tuple[str, ...]]:
        letters: list[tuple[int, int, str]] = []
        accents: list[str] = []
        for character in unicodedata.normalize("NFD", self.value.casefold()):
            if unicodedata.combining(character) and accents:
                accents[-1] += character
                continue
            rank = characterRanks.get(unicodedata.category(character)[0], letterRank)
            isFirst = character in firstPunctuation
            place = firstPunctuation.index(character) if isFirst else letterRank
            letters.append((rank, place, character))
            accents.append("")
        return tuple(letters), tuple(accents)


@final
@dataclass(frozen=True, slots=True, eq=False)
class CellOrderBoolean(CellOrderBase):
    """A boolean, `FALSE` before `TRUE`."""

    orderKind: ClassVar[CellOrderKind] = CellOrderKind.BOOLEAN

    value: bool

    @property
    @override
    def _orderKey(self) -> bool:
        return self.value


@final
@dataclass(frozen=True, slots=True, eq=False)
class CellOrderEmpty(CellOrderBase):
    """An empty cell, which equals every other."""

    orderKind: ClassVar[CellOrderKind] = CellOrderKind.EMPTY

    @property
    @override
    def _orderKey(self) -> None:
        return None


@final
@dataclass(frozen=True, slots=True, eq=False)
class CellOrderError(CellOrderBase):
    """A failed formula, or a value pybers does not recognize, after every other."""

    orderKind: ClassVar[CellOrderKind] = CellOrderKind.ERROR

    @property
    @override
    def _orderKey(self) -> None:
        return None


type CellOrder = (
    CellOrderNumber | CellOrderDuration | CellOrderDateTime | CellOrderText
    | CellOrderBoolean | CellOrderEmpty | CellOrderError
)

validateFamily(CellOrderBase, CellOrder, "orderKind")


def findCellOrder(value: CellValue, kind: CellKind) -> CellOrder:
    """Return a cell's value as it compares, by the kind its record stores."""
    match value:
        case bool():
            return CellOrderBoolean(value)
        case Decimal():
            return CellOrderNumber(value)
        case CurrencyAmount():
            return CellOrderNumber(value.amount)
        case str():
            return CellOrderText(value)
        case datetime.datetime():
            return CellOrderDateTime(value)
        case datetime.timedelta():
            return CellOrderDuration(value)
        case None:
            return CellOrderEmpty() if kind is CellKind.EMPTY else CellOrderError()


__all__ = [
    "CellOrder", "CellOrderBase", "CellOrderBoolean", "CellOrderDateTime",
    "CellOrderDuration", "CellOrderEmpty", "CellOrderError", "CellOrderKind",
    "CellOrderNumber", "CellOrderText", "findCellOrder",
]
