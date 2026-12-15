# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The drawable model: a table, or a frozen value of each other type a sheet places.

A drawable's frame is its frame before rotation, turned about its center, as CSS states
a box before its `rotate` and as Numbers stores it. Its `zIndex` counts the sheet's or
the group's whole order from one at the back, tables included
(findings-07-drawables.md).
"""

from abc import ABC
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, ClassVar, final

from pybers._family import FamilyMember, validateFamily
from pybers.addressing.reference import DrawableReference
from pybers.richtext.tree import RichText
from pybers.style.cells import (
    CellStylePaddingSides,
    CellStyleTextWrap,
    CellStyleVerticalAlign,
)
from pybers.style.fills import Fill
from pybers.style.strokes import Stroke

if TYPE_CHECKING:
    from pybers.table.cells import Table

# Unannotated, because mypy accepts a sentinel as a type only in this exact form.
# A width or height a text box takes from its text, as CSS `auto` sizes a box.
AUTO = sentinel("AUTO")


class DrawableType(StrEnum):
    """The type of a drawable, as Numbers' Insert menu names it."""

    TABLE = "table"
    TEXT_BOX = "text-box"
    SHAPE = "shape"
    IMAGE = "image"
    LINE = "line"
    GROUP = "group"
    CHART = "chart"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class DrawableStyle:
    """A drawable's frame, rotation, flip, order, locks, box and border, None if unset.

    A length is in points and an angle in degrees. `scale` is `(-1, 1)` for a
    horizontal flip, and a vertical flip reads as that turned 180 degrees further. The
    box and the border take the types a cell's take, since each means the same. A
    line's `markerStart` and `markerEnd` are its line ends, as SVG's markers name
    them, `simple-arrow` for Numbers' `simple arrow`.
    """

    left: Decimal | None = None
    top: Decimal | None = None
    width: Decimal | AUTO | None = None
    height: Decimal | AUTO | None = None
    rotate: Decimal | None = None
    scale: tuple[Decimal, Decimal] | None = None
    zIndex: int | None = None
    lock: bool | None = None
    aspectRatioLock: bool | None = None
    opacity: Decimal | None = None
    background: Fill | None = None
    padding: Decimal | CellStylePaddingSides | None = None
    verticalAlign: CellStyleVerticalAlign | None = None
    textWrap: CellStyleTextWrap | None = None
    border: Stroke | None = None
    markerStart: str | None = None
    markerEnd: str | None = None


@dataclass(frozen=True, slots=True)
class DrawableBase(FamilyMember, ABC):
    """A drawable other than a table, its type stated by `drawableType`.

    `_identifier` is its archive, which a save edits in place.
    """

    drawableType: ClassVar[DrawableType]
    drawableStyle: DrawableStyle
    _identifier: int | None = field(
        default=None, repr=False, compare=False, kw_only=True
    )


@final
@dataclass(frozen=True, slots=True)
class DrawableTextBox(DrawableBase):
    """A shape holding only text, sized to its text unless given a width."""

    drawableType: ClassVar[DrawableType] = DrawableType.TEXT_BOX
    richText: RichText

    @property
    def text(self) -> str:
        """Return the text the box holds, its paragraphs joined."""
        return self.richText.text


@final
@dataclass(frozen=True, slots=True)
class DrawableShape(DrawableBase):
    """A shape with an outline, which may hold text."""

    drawableType: ClassVar[DrawableType] = DrawableType.SHAPE
    richText: RichText

    @property
    def text(self) -> str:
        """Return the text the shape holds, its paragraphs joined."""
        return self.richText.text


@final
@dataclass(frozen=True, slots=True)
class DrawableImage(DrawableBase):
    """An image, its data and thumbnail kept in the package as Numbers stored them."""

    drawableType: ClassVar[DrawableType] = DrawableType.IMAGE


@final
@dataclass(frozen=True, slots=True)
class DrawableLine(DrawableBase):
    """A line on a sheet, a connection line included."""

    drawableType: ClassVar[DrawableType] = DrawableType.LINE


@final
@dataclass(frozen=True, slots=True)
class DrawableGroup(DrawableBase):
    """Drawables joined to move, turn and lock as one, its members in their own order.

    Each member's frame is relative to the group's.
    """

    drawableType: ClassVar[DrawableType] = DrawableType.GROUP
    members: tuple[DrawableOther, ...] = ()


@final
@dataclass(frozen=True, slots=True)
class DrawableChart(DrawableBase):
    """A chart, read for its frame and its place in the order."""

    drawableType: ClassVar[DrawableType] = DrawableType.CHART


@final
@dataclass(frozen=True, slots=True)
class DrawableUnknown(DrawableBase):
    """A drawable of an archive type pybers does not interpret, kept in its place."""

    drawableType: ClassVar[DrawableType] = DrawableType.UNKNOWN
    archiveType: int = 0


type DrawableOther = (
    DrawableTextBox | DrawableShape | DrawableImage | DrawableLine | DrawableGroup
    | DrawableChart | DrawableUnknown
)
type Drawable = Table | DrawableOther

validateFamily(DrawableBase, DrawableOther, "drawableType")


def listDrawableReferences(
    sheetName: str, drawables: Sequence[DrawableOther],
    levels: tuple[tuple[str, int], ...] = (),
) -> list[tuple[DrawableReference, DrawableOther]]:
    """Return each drawable with its reference, back to front, groups before members.

    A drawable's place counts the drawables of its type before it in its sheet or group.
    """
    found: list[tuple[DrawableReference, DrawableOther]] = []
    places: Counter[DrawableType] = Counter()
    for drawable in drawables:
        places[drawable.drawableType] += 1
        here = (*levels, (drawable.drawableType.value, places[drawable.drawableType]))
        found.append((DrawableReference(sheetName, here), drawable))
        if isinstance(drawable, DrawableGroup):
            found.extend(listDrawableReferences(sheetName, drawable.members, here))
    return found

__all__ = [
    "AUTO", "Drawable", "DrawableBase", "DrawableChart",
    "DrawableGroup", "DrawableImage", "DrawableLine", "DrawableOther",
    "DrawableShape", "DrawableStyle", "DrawableTextBox", "DrawableType",
    "DrawableUnknown", "listDrawableReferences",
]
