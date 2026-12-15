# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A drawable style update: each matched drawable's style merged, checked and replaced.

A drawable takes the properties Numbers' inspector offers its type
(findings-07-drawables.md). A given property its type lacks is reported as skipped, and
the others still apply. A property pybers reads and does not yet write is rejected only
when its value would change. A locked drawable, or a member of a locked group, rejects
every change but `lock: no`.
"""

from collections.abc import Iterator, Sequence
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

from pybers.document.sheets import SelectionError, Sheet
from pybers.drawable.changes import DrawableChange, DrawableChanges
from pybers.drawable.drawables import (
    AUTO,
    Drawable,
    DrawableGroup,
    DrawableOther,
    DrawableStyle,
    DrawableType,
    horizontalFlip,
    noFlip,
)
from pybers.drawable.text import drawableProperties, formatOpacity
from pybers.errors import WriteError, composeRejection, formatChoiceList, nothingWritten
from pybers.format.text import parseSettingName
from pybers.selection.drawables import findDrawableType
from pybers.selection.selector import SelectorLike
from pybers.status import PartSkip
from pybers.style.cells import CellStyle, findCellStyleRejection
from pybers.style.strokes import formatStroke
from pybers.table.cells import Table

if TYPE_CHECKING:
    from pybers.document.sheets import Document
    from pybers.selection.matching import PartMatch

# Each property by its field name and its CSS name, in the order `show` prints them.
cssNames: dict[str, str] = {parseSettingName(each): each for each in drawableProperties}
frameFields: frozenset[str] = frozenset({"left", "top", "width", "height"})
turnFields: frozenset[str] = frozenset({"rotate", "scale", "aspectRatioLock"})
placeFields: frozenset[str] = frozenset({"lock", "zIndex"})
boxFields: frozenset[str] = frozenset({
    "background", "padding", "verticalAlign", "textWrap",
})
shapeFields: frozenset[str] = (
    frameFields | turnFields | placeFields | boxFields | {"opacity", "border"}
)
# What Numbers' inspector offers each type (findings-07-drawables.md).
offeredFields: dict[DrawableType, frozenset[str]] = {
    DrawableType.TABLE: frameFields | placeFields,
    DrawableType.GROUP: frameFields | turnFields | placeFields,
    DrawableType.IMAGE: frameFields | turnFields | placeFields | {"opacity", "border"},
    DrawableType.LINE: frozenset({
        "left", "top", "rotate", "scale", "opacity", "border", "markerStart",
        "markerEnd",
    }) | placeFields,
    DrawableType.SHAPE: shapeFields,
    DrawableType.TEXT_BOX: shapeFields,
    DrawableType.CHART: frozenset(),
    DrawableType.UNKNOWN: frozenset(),
}
# The subset pybers writes, without the size of a group or a table, set by its parts.
writtenFields: dict[DrawableType, frozenset[str]] = {
    DrawableType.TABLE: frozenset({"left", "top", "lock"}),
    DrawableType.GROUP: frozenset({"left", "top"}) | turnFields | {"lock"},
} | {
    each: frameFields | turnFields | boxFields - {"textWrap"} | {"lock", "opacity"}
    for each in (DrawableType.SHAPE, DrawableType.TEXT_BOX)
} | {
    DrawableType.IMAGE: frameFields | turnFields | {"lock", "opacity"},
    DrawableType.LINE: frozenset({
        "left", "top", "rotate", "scale", "lock", "opacity",
    }),
}
halfTurn: Decimal = Decimal(180)
fullTurn: Decimal = Decimal(360)


def validateDrawableStyle(drawableStyle: DrawableStyle) -> None:
    """Reject a style that states nothing, or an opacity Numbers would not store."""
    if not isinstance(drawableStyle, DrawableStyle):
        raise WriteError(composeRejection(
            f"A {type(drawableStyle).__name__}", "is not a drawable style",
            "Give a `DrawableStyle`", nothingWritten,
        ))
    if drawableStyle == DrawableStyle():
        raise WriteError(composeRejection(
            "The drawable style given", "states no property, so it changes nothing",
            "State at least one property", nothingWritten,
        ))
    rejection = findCellStyleRejection(CellStyle(
        background=drawableStyle.background, padding=drawableStyle.padding,
        verticalAlign=drawableStyle.verticalAlign, textWrap=drawableStyle.textWrap,
    ), nothingWritten)
    if rejection is not None:
        raise WriteError(rejection)
    opacity = drawableStyle.opacity
    if opacity is not None and not (0 <= opacity <= 1 and (opacity * 100) % 1 == 0):
        nearest = min(max(round(opacity * 100), 0), 100)
        raise WriteError(composeRejection(
            f"An opacity of {formatOpacity(opacity)}", "is not a whole percent from 0% "
            "to 100%, and Numbers stores no other",
            f"Give {nearest}%, the nearest it stores", nothingWritten,
        ))


def applyFlip(style: DrawableStyle) -> DrawableStyle:
    """Return a style whose vertical flip is a horizontal one turned 180 degrees more.

    Numbers stores no vertical flip (findings-07-drawables.md), so `scale: 1 -1` adds
    half a turn to the drawable's rotation.
    """
    if style.scale is None or style.scale[1] == 1:
        return style
    turned = ((style.rotate or Decimal(0)) + halfTurn) % fullTurn
    return replace(
        style, rotate=turned, scale=noFlip if style.scale[0] == -1 else horizontalFlip
    )


def isSameProperty(field: str, before: object, after: object) -> bool:
    """Report whether two property values are equal, comparing a border as printed."""
    if field == "border" and before is not None and after is not None:
        return formatStroke(before) == formatStroke(after)  # type: ignore[arg-type]
    return before == after


def listLockedGroups(
    drawables: Sequence[DrawableOther], locked: bool = False
) -> Iterator[tuple[DrawableOther, bool]]:
    """Yield each drawable at any depth, and whether a group holding it is locked."""
    for each in drawables:
        yield each, locked
        if isinstance(each, DrawableGroup):
            yield from listLockedGroups(
                each.members, locked or bool(each.drawableStyle.lock)
            )


def buildReplacedDrawables(
    drawables: tuple[DrawableOther, ...], replacements: dict[int, DrawableOther]
) -> tuple[DrawableOther, ...]:
    """Return drawables with each replacement made, at any depth.

    `replacements` is keyed by the `id` of the drawable replaced. A group is rebuilt
    only when one of its members is, so every other drawable keeps its identity.
    """
    found: list[DrawableOther] = []
    for each in drawables:
        kept = replacements.get(id(each), each)
        if isinstance(kept, DrawableGroup):
            members = buildReplacedDrawables(kept.members, replacements)
            if any(a is not b for a, b in zip(members, kept.members, strict=True)):
                kept = replace(kept, members=members)
        found.append(kept)
    return tuple(found)


def findUpdate(
    reference: str, drawable: Drawable, stated: DrawableStyle, groupLocked: bool
) -> tuple[DrawableStyle, list[str]]:
    """Return a drawable's style with the given properties its type offers applied.

    Also returns the CSS names of the given properties its type lacks. Rejects a change
    pybers does not write, and any change to a locked drawable except unlocking it.
    """
    kind = findDrawableType(drawable)
    before = drawable.drawableStyle
    given = {
        field: getattr(stated, field) for field in cssNames
        if getattr(stated, field) is not None
    }
    lacking = [cssNames[field] for field in given if field not in offeredFields[kind]]
    # An equal value keeps the stored one, as `border: hidden` prints without a width.
    applied = {
        field: value for field, value in given.items()
        if field in offeredFields[kind]
        and not isSameProperty(field, getattr(before, field), value)
    }
    after = applyFlip(replace(before, **applied))
    changed = [
        field for field in cssNames
        if not isSameProperty(field, getattr(before, field), getattr(after, field))
    ]
    if (groupLocked or before.lock) and [each for each in changed if each != "lock"]:
        cause = "sits in a locked group" if groupLocked else "is locked"
        raise WriteError(composeRejection(
            f"`{reference}`", f"{cause}, so pybers changes nothing on it",
            "Unlock it first with `lock: no`" if not groupLocked
            else "Unlock its group first with `lock: no`", nothingWritten,
        ))
    unwritten = [
        each for each in changed
        if each not in writtenFields.get(kind, frozenset())
        or AUTO in (getattr(before, each), getattr(after, each))
    ]
    if unwritten:
        names = formatChoiceList([f"`{cssNames[each]}`" for each in unwritten])
        raise WriteError(composeRejection(
            f"`{reference}`", f"would change its {names}, which pybers reads and does "
            "not write yet", notDone=nothingWritten,
        ))
    return after, lacking


def isDrawableMatch(part: PartMatch) -> bool:
    """Report whether a match is a whole drawable or table, not its cells or text."""
    return part.textSlice is None and (
        part.drawable is not None or part.table is not None and part.cells is None
    )


def updateDrawableStyles(
    document: Document, selector: SelectorLike, drawableStyle: DrawableStyle
) -> DrawableChanges:
    """Change each property a style states on every drawable a selector matches.

    Every match is checked before any is changed, so a rejection changes nothing.
    """
    from pybers.selection.matching import selectParts

    validateDrawableStyle(drawableStyle)
    matched = selectParts(document, selector)
    parts = [each for each in matched if isDrawableMatch(each)]
    if matched and not parts:
        raise SelectionError(composeRejection(
            f"`{selector}`", "selects no drawable, and a drawable style applies to "
            "drawables alone",
            "Select drawables, such as `Sheet 1::@shape` or `Sheet 1::@table`",
            nothingWritten,
        ))
    lockedGroups = {
        id(each): locked for sheet in document.sheets
        for each, locked in listLockedGroups(sheet.drawables)
    }
    planned: list[tuple[Sheet, Drawable, DrawableStyle]] = []
    changes: list[DrawableChange] = []
    skipped = [
        PartSkip(str(each.reference), "is not a drawable")
        for each in matched if not isDrawableMatch(each)
    ]
    lackingParts = 0
    for part in parts:
        assert part.sheet is not None
        drawable: Drawable | None = part.drawable or part.table
        assert drawable is not None
        reference = str(part.reference)
        after, lacking = findUpdate(
            reference, drawable, drawableStyle, lockedGroups.get(id(drawable), False)
        )
        if lacking:
            lackingParts += 1
            skipped.append(
                PartSkip(reference, f"offers no {formatChoiceList(lacking)}")
            )
        planned.append((part.sheet, drawable, after))
        changes.append(DrawableChange(
            part.reference, drawable.drawableStyle, after  # type: ignore[arg-type]
        ))
    if parts and lackingParts == len(parts) and not any(
        each.changed for each in changes
    ):
        raise WriteError(composeRejection(
            f"`{selector}`", "selects drawables offering none of the properties given",
            notDone=nothingWritten,
        ))
    replacements: dict[int, dict[int, DrawableOther]] = {}
    for sheet, drawable, after in planned:
        if isinstance(drawable, Table):
            placement = drawable._placement
            placement.drawableStyle = replace(
                placement.drawableStyle, left=after.left, top=after.top, lock=after.lock
            )
        elif after != drawable.drawableStyle:
            replacements.setdefault(id(sheet), {})[id(drawable)] = replace(
                drawable, drawableStyle=after
            )
    for sheet in document.sheets:
        if id(sheet) in replacements:
            sheet.drawables = buildReplacedDrawables(
                sheet.drawables, replacements[id(sheet)]
            )
    return DrawableChanges(tuple(changes), tuple(skipped))


__all__ = ["updateDrawableStyles"]
