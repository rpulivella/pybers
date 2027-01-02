# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The control a cell presents its value through, beside the format that shows it.

A slider, a stepper and a pop-up menu are controls only, so their value displays through
an ordinary format. A checkbox and a star rating are a format and a control both. See
findings-11-formats.md, "Controls are a format plus a cell spec". Numbers clamps a value
outside a range control, measured in `73-values-typed-over-controls`, while pybers never
clamps, so a control that cannot show a value is dropped by the save.
"""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar, final, override

from pybers._family import FamilyMember, validateFamily
from pybers.absence import UNDETERMINED
from pybers.currency import CurrencyAmount
from pybers.dimensions import Dimensions, DimensionsContext
from pybers.format.formats import CellFormatFamily
from pybers.validation import (
    Validated,
    ValueRule,
    buildKindRule,
    buildNumberRule,
    findNoRejection,
)

if TYPE_CHECKING:
    from pybers.table.values import CellValue

starRatingMaximum: Decimal = Decimal(5)


class CellControlType(StrEnum):
    """The type of control a cell presents its value through."""

    CHECKBOX = "checkbox"
    STAR_RATING = "star-rating"
    SLIDER = "slider"
    STEPPER = "stepper"
    POP_UP_MENU = "pop-up-menu"
    UNKNOWN = "unknown"


def findRangeAmount(value: CellValue) -> Decimal | None:
    """Return the number a range control positions, or None for any other value."""
    if isinstance(value, CurrencyAmount):
        return value.amount
    return value if isinstance(value, Decimal) else None


class CellControlBase(FamilyMember, Validated, ABC):
    """A control a cell presents its value through, named by its `controlType`."""

    __slots__ = ()
    controlType: ClassVar[CellControlType]

    @abstractmethod
    def showsValue(self, value: CellValue) -> bool:
        """Report whether this control can show a value, so the save keeps it."""

    @abstractmethod
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return the size this control takes in its cell."""


def measureControl(context: DimensionsContext) -> Dimensions:
    """Return the size every control measured takes: one line of its cell's text.

    `140` enlarges each to 30 point type, and each row grows alike.
    """
    # Imported here, as reading a font loads fontTools.
    from pybers.richtext.dimensions import measureLine

    return measureLine(context)


# A slider and a stepper hold one range.
rangeRules: frozendict[str, ValueRule] = frozendict({
    each: buildNumberRule(each) for each in ("minimum", "maximum", "increment")
})


@final
@dataclass(frozen=True, slots=True)
class CellControlCheckbox(CellControlBase):
    """A checkbox, over a true or false value."""

    controlType: ClassVar[CellControlType] = CellControlType.CHECKBOX

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return one line of the cell's text."""
        return measureControl(context)

    @override
    def showsValue(self, value: CellValue) -> bool:
        """Report that a checkbox shows any value, as a typed value keeps it."""
        return True


@final
@dataclass(frozen=True, slots=True)
class CellControlStarRating(CellControlBase):
    """A star rating, over a number from 0 to 5."""

    controlType: ClassVar[CellControlType] = CellControlType.STAR_RATING

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return one line of the cell's text."""
        return measureControl(context)

    @override
    def showsValue(self, value: CellValue) -> bool:
        """Report whether a number lies within the stars, or the value is not one."""
        amount = findRangeAmount(value)
        return amount is None or 0 <= amount <= starRatingMaximum


@final
@dataclass(frozen=True, slots=True)
class CellControlSlider(CellControlBase):
    """A slider, from its minimum to its maximum in steps of its increment."""

    controlType: ClassVar[CellControlType] = CellControlType.SLIDER

    minimum: Decimal
    maximum: Decimal
    increment: Decimal

    rules: ClassVar[Mapping[str, ValueRule]] = rangeRules

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return one line of the cell's text."""
        return measureControl(context)

    @override
    def showsValue(self, value: CellValue) -> bool:
        """Report whether a number lies within the range, or the value is not one."""
        amount = findRangeAmount(value)
        return amount is None or self.minimum <= amount <= self.maximum


@final
@dataclass(frozen=True, slots=True)
class CellControlStepper(CellControlBase):
    """A stepper, from its minimum to its maximum in steps of its increment."""

    controlType: ClassVar[CellControlType] = CellControlType.STEPPER

    minimum: Decimal
    maximum: Decimal
    increment: Decimal

    rules: ClassVar[Mapping[str, ValueRule]] = rangeRules

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return one line of the cell's text."""
        return measureControl(context)

    @override
    def showsValue(self, value: CellValue) -> bool:
        """Report whether a number lies within the range, or the value is not one."""
        amount = findRangeAmount(value)
        return amount is None or self.minimum <= amount <= self.maximum


@final
@dataclass(frozen=True, slots=True)
class CellControlPopUpMenu(CellControlBase):
    """A pop-up menu of text items, which starts with its first item or blank."""

    controlType: ClassVar[CellControlType] = CellControlType.POP_UP_MENU

    items: tuple[str, ...]
    startsWithFirstItem: bool

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "items": buildKindRule("items", tuple),
        "startsWithFirstItem": buildKindRule("startsWithFirstItem", bool),
    })

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return one line of the cell's text."""
        return measureControl(context)

    @override
    def showsValue(self, value: CellValue) -> bool:
        """Report whether text is one of the items, or the value is not text."""
        return not isinstance(value, str) or value in self.items


@final
@dataclass(frozen=True, slots=True)
class CellControlUnknown(CellControlBase):
    """A control pybers has not measured, carried through by its interaction type."""

    controlType: ClassVar[CellControlType] = CellControlType.UNKNOWN

    interactionType: int

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "interactionType": findNoRejection,
    })

    @override
    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return no size, since what this control draws is unknown."""
        return Dimensions(UNDETERMINED, UNDETERMINED)

    @override
    def showsValue(self, value: CellValue) -> bool:
        """Report that an unmeasured control shows any value, so it is never dropped."""
        return True


type CellControl = (
    CellControlCheckbox | CellControlStarRating | CellControlSlider
    | CellControlStepper | CellControlPopUpMenu | CellControlUnknown
)

validateFamily(CellControlBase, CellControl, "controlType")

# The format families each control shows its value through, measured across the 190
# documents in the tests on 2026-11-10, a slider's and a stepper's together. See
# findings-11-formats.md, "Which formats each control shows through".
rangeFormatFamilies: frozenset[CellFormatFamily] = frozenset({
    CellFormatFamily.NUMBER, CellFormatFamily.CURRENCY, CellFormatFamily.PERCENT,
    CellFormatFamily.FRACTION, CellFormatFamily.SCIENTIFIC,
    CellFormatFamily.NUMERAL_SYSTEM,
})
controlFormatFamilies: frozendict[CellControlType, frozenset[CellFormatFamily]] = (
    frozendict({
        CellControlType.CHECKBOX: frozenset({CellFormatFamily.CHECKBOX}),
        CellControlType.STAR_RATING: frozenset({CellFormatFamily.STAR_RATING}),
        CellControlType.SLIDER: rangeFormatFamilies,
        CellControlType.STEPPER: rangeFormatFamilies,
        CellControlType.POP_UP_MENU: frozenset({CellFormatFamily.TEXT}),
    })
)


__all__ = [
    "CellControl",
    "CellControlBase",
    "CellControlCheckbox",
    "CellControlPopUpMenu",
    "CellControlSlider",
    "CellControlStarRating",
    "CellControlStepper",
    "CellControlType",
    "CellControlUnknown",
    "controlFormatFamilies",
]
