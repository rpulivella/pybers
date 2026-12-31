# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Where drawables show: the edges of each as drawn, and a group fitted to its members.

Numbers rotates and flips a group about its stored frame, and leaves that frame as it
was when a member goes. The frame it shows is the box around the members instead
(findings-07-drawables.md).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal

from pybers.absence import UNDETERMINED
from pybers.color.colors import findStoredNumber
from pybers.dimensions import DimensionsContext
from pybers.drawable.drawables import (
    AUTO,
    Drawable,
    DrawableGroup,
    DrawableOther,
    DrawableStyle,
    DrawableViewBox,
    horizontalFlip,
    noFlip,
    positionFields,
)
from pybers.style.typography import INITIAL, DocumentStyles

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
    """Return an offset from a center after a counterclockwise rotation about it.

    `y` grows downward, as a sheet's does.
    """
    if not degrees:
        return x, y
    angle = math.radians(float(degrees))
    cosine, sine = Decimal(math.cos(angle)), Decimal(math.sin(angle))
    return x * cosine + y * sine, y * cosine - x * sine


type Point = tuple[Decimal, Decimal]


def isTransformed(style: DrawableStyle) -> bool:
    """Report whether a frame shows rotated or flipped."""
    return bool(style.rotate) or style.scale == horizontalFlip


def applyTransform(style: DrawableStyle, x: Decimal, y: Decimal) -> Point:
    """Return an offset from a frame's center as drawn, flipped and then rotated."""
    if style.scale == horizontalFlip:
        x = -x
    return applyRotation(x, y, style.rotate)


def removeTransforms(groups: Sequence[DrawableGroup], x: Decimal, y: Decimal) -> Point:
    """Return a distance on the sheet as one within the innermost of nested groups."""
    for group in groups:
        style = group.drawableStyle
        x, y = applyRotation(x, y, -(style.rotate or Decimal(0)))
        if style.scale == horizontalFlip:
            x = -x
    return x, y


def listCorners(
    style: DrawableStyle, groups: Sequence[DrawableGroup] = ()
) -> list[Point] | None:
    """Return a frame's corners where its sheet shows them, its own top left first.

    `groups` are those holding it, outermost first. None means a size is automatic.
    """
    left, top, width, height = style.left, style.top, style.width, style.height
    if not (
        isinstance(left, Decimal) and isinstance(top, Decimal)
        and isinstance(width, Decimal) and isinstance(height, Decimal)
    ):
        return None
    halfWidth, halfHeight = width / 2, height / 2
    found: list[Point] = []
    for x, y in ((-halfWidth, -halfHeight), (halfWidth, -halfHeight),
                 (halfWidth, halfHeight), (-halfWidth, halfHeight)):
        x, y = applyRotation(x, y, style.rotate)
        x, y = left + halfWidth + x, top + halfHeight + y
        for group in reversed(groups):
            x, y = findPlaceOutside(group.drawableStyle, x, y)
        found.append((x, y))
    return found


def applyStoredRounding(
    values: Sequence[Decimal], style: DrawableStyle, groups: Sequence[DrawableGroup]
) -> list[Decimal]:
    """Return values as a float32 holds them where a rotation computed them."""
    if style.rotate or any(isTransformed(each.drawableStyle) for each in groups):
        return [findStoredNumber(each) for each in values]
    return list(values)


def findPlaceOutside(style: DrawableStyle, x: Decimal, y: Decimal) -> Point:
    """Return a place within a group's frame as one where the group itself sits."""
    left, top = style.left or Decimal(0), style.top or Decimal(0)
    if not isTransformed(style):
        return left + x, top + y
    assert isinstance(style.width, Decimal) and isinstance(style.height, Decimal)
    centerX, centerY = style.width / 2, style.height / 2
    x, y = applyTransform(style, x - centerX, y - centerY)
    return left + centerX + x, top + centerY + y


def findStyleBounds(
    style: DrawableStyle, groups: Sequence[DrawableGroup] = ()
) -> DrawableBounds | None:
    """Return the edges of a frame as drawn, None where a size is automatic."""
    corners = listCorners(style, groups)
    if corners is None:
        return None
    across, down = [x for x, _ in corners], [y for _, y in corners]
    return DrawableBounds(*applyStoredRounding(
        (min(across), min(down), max(across), max(down)), style, groups
    ))


def findExactPosition(
    style: DrawableStyle, groups: Sequence[DrawableGroup] = ()
) -> dict[str, Decimal | UNDETERMINED]:
    """Return each edge and the center of a frame as drawn, every digit kept.

    One that depends on an automatic size is `UNDETERMINED`.
    """
    bounds, corners = findStyleBounds(style, groups), listCorners(style, groups)
    if bounds is not None and corners is not None:
        # The center is between opposite corners, which a rotation leaves in place.
        (x, y), (oppositeX, oppositeY) = corners[0], corners[2]
        centerX, centerY = applyStoredRounding(
            ((x + oppositeX) / 2, (y + oppositeY) / 2), style, groups
        )
        return {
            "leftEdge": bounds.left, "topEdge": bounds.top,
            "rightEdge": bounds.right, "bottomEdge": bounds.bottom,
            "centerX": centerX, "centerY": centerY,
        }
    found: dict[str, Decimal | UNDETERMINED] = dict.fromkeys(
        positionFields, UNDETERMINED
    )
    if isTransformed(replace(style, scale=None)) or any(
        isTransformed(each.drawableStyle) for each in groups
    ):
        return found
    for start, size, near, middle, far in (
        ("left", "width", "leftEdge", "centerX", "rightEdge"),
        ("top", "height", "topEdge", "centerY", "bottomEdge"),
    ):
        place, length = getattr(style, start), getattr(style, size)
        if place is None:
            continue
        place += sum(
            (getattr(each.drawableStyle, start) or Decimal(0) for each in groups),
            Decimal(0),
        )
        found[near] = place
        if isinstance(length, Decimal):
            found[middle], found[far] = place + length / 2, place + length
    return found


def findPosition(
    style: DrawableStyle, groups: Sequence[DrawableGroup] = ()
) -> dict[str, Decimal | UNDETERMINED]:
    """Return each edge and the center of a frame as its sheet shows it, by field.

    Each is the float32 a `left` or a `top` stores, since setting one becomes either.
    """
    return {
        field: each if each is UNDETERMINED else findStoredNumber(each)
        for field, each in findExactPosition(style, groups).items()
    }


def findDrawnStyle(drawable: Drawable, styles: DocumentStyles) -> DrawableStyle:
    """Return a drawable's style, each automatic size as drawn where it is known.

    A group whose frame turns with an auto-sized member in it has no size pybers knows.
    """
    style = drawable.drawableStyle
    if isinstance(drawable, DrawableGroup) and (
        findMembersBounds(drawable.drawables) is None
    ):
        style = replace(style, width=AUTO, height=AUTO)
        if isTransformed(style):
            return style
    if style.width is not AUTO and style.height is not AUTO:
        return style
    drawn = drawable.dimensionsComputed(DimensionsContext(styles))
    return replace(
        style,
        width=drawn.width if style.width is AUTO and drawn.width is not UNDETERMINED
        else style.width,
        height=drawn.height if style.height is AUTO
        and drawn.height is not UNDETERMINED else style.height,
    )


def findMembersBounds(members: Sequence[DrawableOther]) -> DrawableBounds | None:
    """Return the box around members, None for none or one auto-sized."""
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


def resolveInnerFrame(style: DrawableStyle, box: DrawableBounds) -> DrawableStyle:
    """Return the frame of a box within a frame rotated about its own center.

    The box is a group's members or an image's visible part, drawn in the same place. A
    frame the box already fits is returned as is.
    """
    left, top, width, height = style.left, style.top, style.width, style.height
    if not (
        isinstance(left, Decimal) and isinstance(top, Decimal)
        and isinstance(width, Decimal) and isinstance(height, Decimal)
    ) or all(abs(each) <= fitTolerance for each in (
        box.left, box.top, box.width - width, box.height - height
    )):
        return style
    x, y = findPlaceOutside(
        style, box.left + box.width / 2, box.top + box.height / 2
    )
    return replace(
        style, left=findStoredNumber(x - box.width / 2),
        top=findStoredNumber(y - box.height / 2), width=findStoredNumber(box.width),
        height=findStoredNumber(box.height),
    )


def moveInnerFrame(
    stored: DrawableStyle, box: DrawableBounds, style: DrawableStyle
) -> DrawableStyle:
    """Return the style to store so that a box within its frame shows as `style` does.

    `style` itself is returned where the box fits its frame.
    The stored frame moves as far as the box and keeps its size, as Numbers moves a
    group that lost a member (`121w`) and rotates a cropped image (`35d`).
    """
    before = replace(stored, rotate=style.rotate, scale=style.scale)
    shown = resolveInnerFrame(before, box)
    if shown is before:
        return style
    assert style.left is not None and style.top is not None
    assert shown.left is not None and shown.top is not None
    moved = shiftFrame(before, style.left - shown.left, style.top - shown.top)
    return replace(
        style, left=moved.left, top=moved.top, width=before.width, height=before.height
    )


def findImageFrame(
    style: DrawableStyle,
) -> tuple[DrawableStyle, DrawableBounds | None]:
    """Return the whole image an image shown as `style` crops, and where its crop sits.

    The crop scales from the image's own points to the frame shown, so the whole image
    is its natural size at that scale, placed so the crop shows where `style` does.
    """
    box = style.objectViewBox
    if not isinstance(box, DrawableViewBox):
        return style, None
    assert isinstance(style.width, Decimal) and isinstance(style.height, Decimal)
    assert style.naturalWidth is not None and style.naturalHeight is not None
    x, y = style.width / box.width, style.height / box.height
    crop = findCropBounds(box, x, y)
    whole = replace(
        style, width=findStoredNumber(style.naturalWidth * x),
        height=findStoredNumber(style.naturalHeight * y),
    )
    return moveInnerFrame(whole, crop, style), crop


def resolveImageCrop(
    style: DrawableStyle, box: DrawableViewBox | INITIAL
) -> DrawableStyle:
    """Return an image's style showing another crop, the whole image held still."""
    whole, _ = findImageFrame(style)
    if not isinstance(box, DrawableViewBox):
        return replace(whole, objectViewBox=box)
    return replace(
        resolveInnerFrame(whole, findCropBounds(box, *findImageScale(whole))),
        objectViewBox=box,
    )


def findImageScale(whole: DrawableStyle) -> tuple[Decimal, Decimal]:
    """Return how far a whole image's frame scales its natural size, across and down."""
    assert isinstance(whole.width, Decimal) and isinstance(whole.height, Decimal)
    assert whole.naturalWidth is not None and whole.naturalHeight is not None
    return whole.width / whole.naturalWidth, whole.height / whole.naturalHeight


def findCropBounds(box: DrawableViewBox, x: Decimal, y: Decimal) -> DrawableBounds:
    """Return where a crop sits within its whole image, scaled across and down."""
    return DrawableBounds(
        box.x * x, box.y * y, (box.x + box.width) * x, (box.y + box.height) * y
    )


def applyGroupTransform(
    group: DrawableStyle, member: DrawableStyle
) -> DrawableStyle | None:
    """Return a member's style in its group's place, with the group's flip and rotation.

    The member keeps the center it is drawn at, as Numbers ungroups (`127b`, `127c`).
    None means a size is automatic, so a transformed group's member has no known center.
    """
    if not isTransformed(group):
        return shiftFrame(member, group.left or Decimal(0), group.top or Decimal(0))
    width, height = member.width, member.height
    if not (isinstance(width, Decimal) and isinstance(height, Decimal)):
        return None
    x, y = findPlaceOutside(
        group, (member.left or Decimal(0)) + width / 2,
        (member.top or Decimal(0)) + height / 2,
    )
    flipped = group.scale == horizontalFlip
    own = member.rotate or Decimal(0)
    return replace(
        member, left=findStoredNumber(x - width / 2),
        top=findStoredNumber(y - height / 2),
        rotate=((group.rotate or Decimal(0)) + (-own if flipped else own)) % 360,
        scale=(noFlip if member.scale == horizontalFlip else horizontalFlip) if flipped
        else member.scale,
    )


def removeGroupTransform(
    group: DrawableGroup, style: DrawableStyle
) -> DrawableStyle | None:
    """Return a style in a group's own frame, keeping its position on the sheet.

    The inverse of `applyGroupTransform`. None means a size is automatic, so a rotated
    or flipped group has no known center for placing it.
    """
    frame = group.drawableStyle
    if not isTransformed(frame):
        return shiftFrame(
            style, -(frame.left or Decimal(0)), -(frame.top or Decimal(0))
        )
    width, height = style.width, style.height
    groupWidth, groupHeight = frame.width, frame.height
    if not all(
        isinstance(each, Decimal) for each in (width, height, groupWidth, groupHeight)
    ):
        return None
    assert isinstance(width, Decimal) and isinstance(height, Decimal)
    assert isinstance(groupWidth, Decimal) and isinstance(groupHeight, Decimal)
    centerX = (frame.left or Decimal(0)) + groupWidth / 2
    centerY = (frame.top or Decimal(0)) + groupHeight / 2
    x, y = removeTransforms(
        [group],
        (style.left or Decimal(0)) + width / 2 - centerX,
        (style.top or Decimal(0)) + height / 2 - centerY,
    )
    flipped = frame.scale == horizontalFlip
    drawn = style.rotate or Decimal(0)
    turn = frame.rotate or Decimal(0)
    return replace(
        style, left=findStoredNumber(groupWidth / 2 + x - width / 2),
        top=findStoredNumber(groupHeight / 2 + y - height / 2),
        rotate=((turn - drawn) if flipped else (drawn - turn)) % 360,
        scale=(noFlip if style.scale == horizontalFlip else horizontalFlip) if flipped
        else style.scale,
    )


def applyMemberScale(member: DrawableStyle, x: Decimal, y: Decimal) -> DrawableStyle:
    """Return a member's frame once its group scales across and down from its corner.

    Its center scales, and it keeps its rotation, its size the extent along its own axes
    of its outline scaled, which skews a rotated member as Numbers does (`127e`). One
    sized to its text only moves.
    """
    width, height = member.width, member.height
    if not (isinstance(width, Decimal) and isinstance(height, Decimal)):
        return replace(
            member, left=findStoredNumber((member.left or Decimal(0)) * x),
            top=findStoredNumber((member.top or Decimal(0)) * y),
        )
    angle = math.radians(float(member.rotate or 0))
    cosine, sine = Decimal(abs(math.cos(angle))), Decimal(abs(math.sin(angle)))
    skew = abs(x - y) * sine * cosine
    across = width * (x * cosine * cosine + y * sine * sine) + height * skew
    down = height * (x * sine * sine + y * cosine * cosine) + width * skew
    centerX = ((member.left or Decimal(0)) + width / 2) * x
    centerY = ((member.top or Decimal(0)) + height / 2) * y
    return replace(
        member, left=findStoredNumber(centerX - across / 2),
        top=findStoredNumber(centerY - down / 2), width=findStoredNumber(across),
        height=findStoredNumber(down),
    )


def applyGroupSize(group: DrawableGroup, style: DrawableStyle) -> DrawableGroup:
    """Return a group restyled, its members scaled to a new size as Numbers scales them.

    A group is stored at its members' sizes and never as a scale (`121j`).
    """
    before = group.drawableStyle
    width, height = style.width, style.height
    if (width, height) == (before.width, before.height) or not all(
        isinstance(each, Decimal) and each
        for each in (width, height, before.width, before.height)
    ):
        return replace(group, drawableStyle=style)
    assert isinstance(width, Decimal) and isinstance(height, Decimal)
    assert isinstance(before.width, Decimal) and isinstance(before.height, Decimal)
    x, y = width / before.width, height / before.height
    members = tuple(
        applyGroupSize(each, applyMemberScale(each.drawableStyle, x, y))
        if isinstance(each, DrawableGroup)
        else replace(each, drawableStyle=applyMemberScale(each.drawableStyle, x, y))
        for each in group.drawables
    )
    return resolveGroupFrame(replace(group, drawableStyle=style, drawables=members))


def findMembersCorner(
    members: Sequence[DrawableOther],
) -> tuple[Decimal, Decimal] | None:
    """Return members' top left corner, an auto-sized one's as stored, None if unplaced.

    An auto-sized member keeps its stored place in its group whatever its rotation, so
    its stored corner places the group without moving it (findings-07-drawables.md).
    """
    corners: list[tuple[Decimal, Decimal]] = []
    for each in members:
        style = each.drawableStyle
        bounds = findStyleBounds(style)
        if bounds is not None:
            corners.append((bounds.left, bounds.top))
        elif style.left is None or style.top is None:
            return None
        else:
            corners.append((style.left, style.top))
    if not corners:
        return None
    return min(x for x, _ in corners), min(y for _, y in corners)


def resolveGroupFrame(group: DrawableGroup) -> DrawableGroup:
    """Return a group whose frame is the box around its members, drawn in one place.

    A group holding an auto-sized text box has an automatic size, its corner its
    members', and one whose corner is unknown or whose frame is rotated is returned as
    is.
    """
    box = findMembersBounds(group.drawables)
    if box is None:
        corner = findMembersCorner(group.drawables)
        if corner is None or isTransformed(group.drawableStyle):
            return group
        x, y = corner
        frame = group.drawableStyle
        return replace(group, drawableStyle=replace(
            frame, left=(frame.left or Decimal(0)) + x,
            top=(frame.top or Decimal(0)) + y,
            width=AUTO, height=AUTO,
        ), drawables=tuple(
            replace(each, drawableStyle=shiftFrame(each.drawableStyle, -x, -y))
            for each in group.drawables
        ))
    style = resolveInnerFrame(group.drawableStyle, box)
    if style is group.drawableStyle:
        return group
    return replace(group, drawableStyle=style, drawables=tuple(
        replace(each, drawableStyle=shiftFrame(
            each.drawableStyle, -box.left, -box.top
        )) for each in group.drawables
    ))


__all__ = [
    "DrawableBounds", "findDrawnStyle", "findExactPosition", "findImageFrame",
    "findImageScale",
    "findMembersBounds", "findPosition", "moveInnerFrame", "resolveImageCrop",
    "findStyleBounds", "isTransformed", "listCorners", "removeTransforms",
    "applyGroupTransform", "resolveGroupFrame",
    "applyGroupSize", "removeGroupTransform", "resolveInnerFrame", "applyMemberScale",
    "shiftFrame",
]
