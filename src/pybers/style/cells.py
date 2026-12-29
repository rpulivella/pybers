# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A cell's box: its fill, padding, vertical alignment and text wrap.

A `CellStyle` holds what a cell's own style states, as a CSS inline style does, so a
property is None while the cell inherits it from its table. Frozen, because Numbers
shares one style among every cell styled alike.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum
from typing import ClassVar

from pybers.color.colors import Color
from pybers.errors import Message, composeRejection
from pybers.format.text import parseSettingName
from pybers.style.fills import Fill, FillGradient, FillImage, FillNone
from pybers.validation import Validated, ValueRule, buildKindRule, buildNumberRule

# One length per side, in CSS order: top, right, bottom, left.
type CellStylePaddingSides = tuple[Decimal, Decimal, Decimal, Decimal]


class CellStyleVerticalAlign(StrEnum):
    """Where a cell's text sits between its top and bottom padding."""

    TOP = "top"
    MIDDLE = "middle"
    BOTTOM = "bottom"


class CellStyleTextWrap(StrEnum):
    """Whether a cell's text wraps within its width."""

    WRAP = "wrap"
    NOWRAP = "nowrap"


class CellStyleProperty(StrEnum):
    """One property a cell style states, by the name CSS gives it."""

    BACKGROUND = "background"
    PADDING = "padding"
    VERTICAL_ALIGN = "vertical-align"
    TEXT_WRAP = "text-wrap"

    @property
    def fieldName(self) -> str:
        """Return the `CellStyle` field holding this property, `verticalAlign`."""
        return parseSettingName(self.value)


def findFillRejection(fill: object) -> Message | None:
    """Return why a fill cannot be a background pybers writes, or None."""
    if isinstance(fill, FillGradient | FillImage):
        return composeRejection(
            f"A background of type `{fill.fillType}`", "is not supported",
            "Provide a `Color` or `FillNone`",
        )
    return buildKindRule("background", Color, FillNone)(fill)


def findPaddingRejection(padding: object) -> Message | None:
    """Return why a padding is not one length Numbers offers, or None."""
    if isinstance(padding, tuple):
        return composeRejection(
            f"A padding of {len(padding)} sides", "is not supported",
            "Provide one length for every side",
        )
    return buildNumberRule(
        "padding", Decimal(0), fix="Provide 0pt or a greater length"
    )(padding)


@dataclass(frozen=True, slots=True, init=False)
class CellStyle(Validated):
    """What a cell's own style states about its box, each property None when inherited.

    `padding` is points on every side, or one per side for a table imported uneven.
    """

    background: Fill | None = None
    padding: Decimal | CellStylePaddingSides | None = None
    verticalAlign: CellStyleVerticalAlign | None = None
    textWrap: CellStyleTextWrap | None = None

    rules: ClassVar[Mapping[str, ValueRule]] = frozendict({
        "background": findFillRejection,
        "padding": findPaddingRejection,
        "verticalAlign": buildKindRule("vertical alignment", CellStyleVerticalAlign),
        "textWrap": buildKindRule("text wrap", CellStyleTextWrap),
    })

    def __init__(
        self,
        background: Fill | None = None,
        padding: Decimal | int | CellStylePaddingSides | None = None,
        verticalAlign: CellStyleVerticalAlign | None = None,
        textWrap: CellStyleTextWrap | None = None,
    ) -> None:
        """Hold a box's properties, converting an int padding to a Decimal."""
        if isinstance(padding, int) and not isinstance(padding, bool):
            padding = Decimal(padding)
        object.__setattr__(self, "background", background)
        object.__setattr__(self, "padding", padding)
        object.__setattr__(self, "verticalAlign", verticalAlign)
        object.__setattr__(self, "textWrap", textWrap)


# What a cell shows where no style states otherwise: no fill, 4pt, top, wrapping.
# Numbers' own section styles state these, measured in findings-03-structure.md.
numbersCellStyle: CellStyle = CellStyle(
    background=FillNone(), padding=Decimal(4),
    verticalAlign=CellStyleVerticalAlign.TOP, textWrap=CellStyleTextWrap.WRAP,
)

# The cell style every section of a table pybers adds specifies, the reset: no wrapping.
resetCellStyle: CellStyle = CellStyle(textWrap=CellStyleTextWrap.NOWRAP)
# What every cell of a table pybers adds shows: Numbers' own box, not wrapping.
createdCellStyle: CellStyle = replace(
    numbersCellStyle, textWrap=CellStyleTextWrap.NOWRAP
)


def findInsets(box: CellStyle) -> tuple[Decimal, Decimal]:
    """Return the padding a box takes across, left and right, and down."""
    padding = numbersCellStyle.padding if box.padding is None else box.padding
    if isinstance(padding, Decimal):
        return 2 * padding, 2 * padding
    assert padding is not None
    # In CSS order, so the sides alternate between down and across.
    return sum(padding[1::2], Decimal(0)), sum(padding[::2], Decimal(0))


def findUnwritablePart(cellStyle: CellStyle) -> str | None:
    """Return what a style holds that pybers cannot write, `a gradient fill`, or None.

    The one place a style a cell already holds is judged, so a change over it is
    rejected in the reader's terms.
    """
    background = cellStyle.background
    if isinstance(background, FillGradient | FillImage):
        return {"gradient": "a gradient fill", "image": "an image fill"}[
            background.fillType.value
        ]
    return "uneven padding" if isinstance(cellStyle.padding, tuple) else None


def findOverrides(
    cellStyle: CellStyle | None, inherited: CellStyle
) -> CellStyle | None:
    """Return what a style states beyond what the cell inherits, None when nothing.

    The one place an override equal to the inherited value is dropped: a request
    is reduced here, and the save writes what the cell asked for.
    """
    if cellStyle is None:
        return None
    background, padding = cellStyle.background, cellStyle.padding
    verticalAlign, textWrap = cellStyle.verticalAlign, cellStyle.textWrap
    overrides = CellStyle(
        background=None if background == inherited.background else background,
        padding=None if padding == inherited.padding else padding,
        verticalAlign=(
            None if verticalAlign == inherited.verticalAlign else verticalAlign
        ),
        textWrap=None if textWrap == inherited.textWrap else textWrap,
    )
    return None if overrides == CellStyle() else overrides


__all__ = [
    "CellStyle", "CellStylePaddingSides", "CellStyleProperty", "CellStyleTextWrap",
    "CellStyleVerticalAlign", "createdCellStyle",
    "findOverrides", "findUnwritablePart", "numbersCellStyle", "resetCellStyle",
]
