# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Where drawables show: the edges of each as drawn, and a group fitted to its members.

Numbers turns and flips a group about its stored frame, and leaves that frame as it was
when a member goes. The frame it shows is the box around the members instead
(findings-07-drawables.md).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal

from pybers.color.colors import findStoredNumber
from pybers.drawable.drawables import (
    DrawableGroup,
    DrawableOther,
    DrawableStyle,
    horizontalFlip,
)

# A stored frame this near its members' box fits it, float32 rounding aside.
fitTolerance: Decimal = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class DrawableBounds:
    """The edges of a drawable as drawn, in points."""

    left: Decimal
    top: Decimal
    right: Decimal
    bottom: Decimal

    @property
    def width(self) -> Decimal:
        """Return the distance between the left and right edges."""
        return self.right - self.left

    @property
    def height(self) -> Decimal:
        """Return the distance between the top and bottom edges."""
        return self.bottom - self.top


def applyRotation(
    x: Decimal, y: Decimal, degrees: Decimal | None
) -> tuple[Decimal, Decimal]:
    """Return an offset from a center after a counterclockwise turn about it.

    `y` grows downward, as a sheet's does.
    """
    if not degrees:
        return x, y
    angle = math.radians(float(degrees))
    cosine, sine = Decimal(math.cos(angle)), Decimal(math.sin(angle))
    return x * cosine + y * sine, y * cosine - x * sine


def findStyleBounds(style: DrawableStyle) -> DrawableBounds | None:
    """Return the edges of a frame after its rotation, None where a size is automatic.
    """
    left, top, width, height = style.left, style.top, style.width, style.height
    if not (
        isinstance(left, Decimal) and isinstance(top, Decimal)
        and isinstance(width, Decimal) and isinstance(height, Decimal)
    ):
        return None
    if not style.rotate:
        return DrawableBounds(left, top, left + width, top + height)
    # Opposite corners mirror each other about the center, so two give the extent.
    corners = [
        applyRotation(width / 2, each, style.rotate)
        for each in (height / 2, -height / 2)
    ]
    halfWidth = max(abs(x) for x, _ in corners)
    halfHeight = max(abs(y) for _, y in corners)
    x, y = left + width / 2, top + height / 2
    return DrawableBounds(*(findStoredNumber(each) for each in (
        x - halfWidth, y - halfHeight, x + halfWidth, y + halfHeight,
    )))


def findMembersBounds(members: Sequence[DrawableOther]) -> DrawableBounds | None:
    """Return the box around members, None for none or one sized to its text."""
    found = [findStyleBounds(each.drawableStyle) for each in members]
    known = [each for each in found if each is not None]
    if not known or len(known) != len(found):
        return None
    return DrawableBounds(
        min(each.left for each in known), min(each.top for each in known),
        max(each.right for each in known), max(each.bottom for each in known),
    )


def shiftFrame(style: DrawableStyle, x: Decimal, y: Decimal) -> DrawableStyle:
    """Return a style whose frame is moved by a distance."""
    if style.left is None or style.top is None:
        return style
    return replace(style, left=style.left + x, top=style.top + y)


def resolveGroupFrame(group: DrawableGroup) -> DrawableGroup:
    """Return a group whose frame is the box around its members, drawn in one place.

    A group already fitting, or holding a text box sized to its text, is returned as is.
    """
    style, bounds = group.drawableStyle, findMembersBounds(group.members)
    left, top, width, height = style.left, style.top, style.width, style.height
    if bounds is None or not (
        isinstance(left, Decimal) and isinstance(top, Decimal)
        and isinstance(width, Decimal) and isinstance(height, Decimal)
    ) or all(abs(each) <= fitTolerance for each in (
        bounds.left, bounds.top, bounds.width - width, bounds.height - height
    )):
        return group
    # The box's center, from the center the group turns and flips about.
    x = bounds.left + bounds.width / 2 - width / 2
    y = bounds.top + bounds.height / 2 - height / 2
    if style.scale == horizontalFlip:
        x = -x
    x, y = applyRotation(x, y, style.rotate)
    return replace(
        group,
        drawableStyle=replace(
            style,
            left=findStoredNumber(left + width / 2 + x - bounds.width / 2),
            top=findStoredNumber(top + height / 2 + y - bounds.height / 2),
            width=bounds.width, height=bounds.height,
        ),
        members=tuple(replace(each, drawableStyle=shiftFrame(
            each.drawableStyle, -bounds.left, -bounds.top
        )) for each in group.members),
    )


__all__ = [
    "DrawableBounds", "findMembersBounds", "findStyleBounds",
    "resolveGroupFrame", "shiftFrame",
]
