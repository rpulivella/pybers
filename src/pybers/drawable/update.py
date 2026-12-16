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

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

from pybers.addressing.reference import DrawableReference, TableReference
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
    iterateDrawables,
    noFlip,
)
from pybers.drawable.text import drawableProperties
from pybers.errors import WriteError, composeRejection, formatChoiceList, nothingWritten
from pybers.format.text import parseSettingName
from pybers.selection.drawables import findDrawableType
from pybers.selection.selector import SelectorLike
from pybers.status import PartSkip
from pybers.style.strokes import formatStroke

if TYPE_CHECKING:
    from pybers.document.sheets import Document
    from pybers.selection.matching import PartMatch

# A drawable to change, with its sheet and the reference its change reports.
type DrawableTarget = tuple[Sheet, Drawable, DrawableReference | TableReference]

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
    DrawableType.TABLE: frozenset({"left", "top"}) | placeFields,
    DrawableType.GROUP: frozenset({"left", "top"}) | turnFields | placeFields,
} | {
    each: shapeFields - {"textWrap", "border"}
    for each in (DrawableType.SHAPE, DrawableType.TEXT_BOX)
} | {
    DrawableType.IMAGE: frameFields | turnFields | placeFields | {"opacity"},
    DrawableType.LINE: frozenset({
        "left", "top", "rotate", "scale", "opacity",
    }) | placeFields,
}
halfTurn: Decimal = Decimal(180)
fullTurn: Decimal = Decimal(360)


def validateDrawableStyle(drawableStyle: DrawableStyle) -> None:
    """Reject anything an edit cannot apply: no style, an empty one, or an invalid one.
    """
    if not isinstance(drawableStyle, DrawableStyle):
        raise WriteError(composeRejection(
            f"A {type(drawableStyle).__name__}", "is not a drawable style",
            "Give a `DrawableStyle`", nothingWritten,
        ))
    if drawableStyle == DrawableStyle():
        raise WriteError(composeRejection(
            "The drawable style given",
            "states no property",
            "State at least one property",
            nothingWritten,
        ))
    drawableStyle.validate()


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


def findZIndex(drawable: Drawable) -> int:
    """Return a drawable's place in its order, counted from one at the back."""
    return drawable.drawableStyle.zIndex or 0


def findReordered(
    reference: str, moved: Drawable, siblings: Sequence[Drawable], zIndex: int
) -> list[Drawable]:
    """Return siblings back to front with one moved to a place among them.

    The others keep their order, as Numbers' Arrange buttons keep it
    (findings-07-drawables.md).
    """
    if zIndex > len(siblings):
        alone = len(siblings) == 1
        raise WriteError(composeRejection(
            f"`{reference}`", f"cannot be ordered at z-index {zIndex} since "
            + ("it is the only drawable" if alone
               else f"only {len(siblings)} drawables share its order"),
            f"Specify z-index 1{'' if alone else f' to {len(siblings)}'} instead",
            nothingWritten,
        ))
    ordered = [each for each in sorted(siblings, key=findZIndex) if each is not moved]
    ordered.insert(zIndex - 1, moved)
    return ordered


def buildReplacedDrawables(
    drawables: tuple[DrawableOther, ...], replacements: dict[int, DrawableOther]
) -> tuple[DrawableOther, ...]:
    """Return drawables with each replacement made, at any depth.

    `replacements` is keyed by the `id` of the drawable replaced. A group is rebuilt
    only when one of its members is, so every other drawable keeps its identity. Each
    level is returned back to front.
    """
    found: list[DrawableOther] = []
    for each in drawables:
        kept = replacements.get(id(each), each)
        if isinstance(kept, DrawableGroup):
            members = buildReplacedDrawables(kept.members, replacements)
            if any(a is not b for a, b in zip(members, kept.members, strict=True)):
                kept = replace(kept, members=members)
        found.append(kept)
    return tuple(sorted(found, key=findZIndex))


def validateTextBoxSize(reference: str, stated: DrawableStyle) -> None:
    """Reject a height, which Numbers always fits to the text, or a width of nothing."""
    if isinstance(stated.height, Decimal):
        raise WriteError(composeRejection(
            f"`{reference}`", "is a text box. Its height is always automatic",
            "Omit `height`, or provide `auto`", nothingWritten,
        ))
    if stated.width == 0:
        raise WriteError(composeRejection(
            f"`{reference}`", "is a text box. Its width cannot be zero",
            "Provide a length greater than 0pt, or `auto`", nothingWritten,
        ))


def validateUnlocked(reference: str, drawable: Drawable, groupLocked: bool) -> None:
    """Reject an edit to a drawable that is locked or in a locked group."""
    if groupLocked:
        raise WriteError(composeRejection(
            f"`{reference}`", "sits in a locked group",
            "Unlock its group first with `lock: no`", nothingWritten,
        ))
    if drawable.drawableStyle.lock:
        raise WriteError(composeRejection(
            f"`{reference}`", "is locked", "Unlock it first with `lock: no`",
            nothingWritten,
        ))


def selectDrawables(
    document: Document, selector: SelectorLike
) -> tuple[list[PartMatch], list[PartMatch]]:
    """Return the matching drawables and text slices, then all other matches.

    A selector that matches parts but no drawable is rejected.
    """
    from pybers.selection.matching import selectParts

    matched = selectParts(document, selector)
    parts = [
        each for each in matched
        if each.drawable is not None or isDrawableMatch(each)
    ]
    if matched and not parts:
        raise SelectionError(composeRejection(
            f"`{selector}`", "selects no drawable",
            "Select drawables, such as `Sheet 1::@shape` or `Sheet 1::@table`",
            nothingWritten,
        ))
    return parts, [each for each in matched if each not in parts]


def findUpdate(
    reference: str, drawable: Drawable, stated: DrawableStyle, groupLocked: bool
) -> tuple[DrawableStyle, list[str]]:
    """Return a drawable's style with the given properties its type offers applied.

    Also returns the CSS names of the given properties its type lacks. Rejects a change
    pybers does not write, and any change to a locked drawable except unlocking it.
    """
    kind = findDrawableType(drawable)
    before = drawable.drawableStyle
    if kind is DrawableType.TEXT_BOX:
        validateTextBoxSize(reference, stated)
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
    if [each for each in changed if each != "lock"]:
        validateUnlocked(reference, drawable, groupLocked)
    unwritten = [
        each for each in changed
        if each not in writtenFields.get(kind, frozenset())
        or AUTO in (getattr(before, each), getattr(after, each))
    ]
    if unwritten:
        names = formatChoiceList([f"`{cssNames[each]}`" for each in unwritten])
        raise WriteError(composeRejection(
            f"Changing {names} on `{reference}`", "is not supported",
            notDone=nothingWritten,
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
    """Change each property a style states on every drawable a selector matches."""
    validateDrawableStyle(drawableStyle)
    parts, others = selectDrawables(document, selector)
    targets: list[DrawableTarget] = []
    for part in parts:
        drawable: Drawable | None = part.drawable or part.table
        if part.textSlice is not None:
            others.append(part)
            continue
        assert part.sheet is not None and drawable is not None
        assert isinstance(part.reference, DrawableReference | TableReference)
        targets.append((part.sheet, drawable, part.reference))
    changes = applyDrawableStyle(
        document.sheets, targets, drawableStyle, str(selector)
    )
    return replace(changes, skipped=(
        *(PartSkip(str(each.reference), "is not a drawable") for each in others),
        *changes.skipped,
    ))


def applyDrawableStyle(
    sheets: Sequence[Sheet], targets: Sequence[DrawableTarget],
    drawableStyle: DrawableStyle, selected: str,
) -> DrawableChanges:
    """Change each property a style states on each target.

    A rejection of them all quotes `selected`. Every target is checked before any is
    changed, so a rejection changes nothing.
    """
    holders = {
        id(each): groups for sheet in sheets
        for each, groups in iterateDrawables(sheet.drawables)
    }
    planned: list[tuple[Drawable, DrawableStyle]] = []
    changes: list[DrawableChange] = []
    skipped: list[PartSkip] = []
    lackingParts = 0
    reordered: dict[int, list[Drawable]] = {}
    for sheet, drawable, target in targets:
        reference = str(target)
        groups = holders.get(id(drawable), ())
        after, lacking = findUpdate(
            reference, drawable, drawableStyle,
            any(group.drawableStyle.lock for group in groups),
        )
        if drawableStyle.zIndex is not None and "z-index" not in lacking:
            holder: Sheet | DrawableGroup = groups[-1] if groups else sheet
            if id(holder) in reordered:
                raise WriteError(composeRejection(
                    f"`{selected}`",
                    "selects several drawables. Only one can take z-index "
                    f"{drawableStyle.zIndex}",
                    "Select one drawable in each sheet or group",
                    nothingWritten,
                ))
            reordered[id(holder)] = findReordered(
                reference, drawable,
                holder.members if isinstance(holder, DrawableGroup)
                else [*holder.tables, *holder.drawables],
                drawableStyle.zIndex,
            )
        if lacking:
            lackingParts += 1
            skipped.append(
                PartSkip(reference, f"offers no {formatChoiceList(lacking)}")
            )
        planned.append((drawable, after))
        changes.append(DrawableChange(target, drawable.drawableStyle, after))
    if targets and lackingParts == len(targets) and not any(
        each.changed for each in changes
    ):
        raise WriteError(composeRejection(
            f"`{selected}`", skipped[0].reason if len(targets) == 1
            else "selects drawables offering none of the properties given",
            notDone=nothingWritten,
        ))
    styles = {id(drawable): after for drawable, after in planned}
    for ordered in reordered.values():
        for zIndex, each in enumerate(ordered, start=1):
            styles[id(each)] = replace(
                styles.get(id(each), each.drawableStyle), zIndex=zIndex
            )
    for sheet in sheets:
        for table in sheet.tables:
            if (restyled := styles.get(id(table))) is not None:
                table._placement.drawableStyle = replace(
                    table._placement.drawableStyle,
                    left=restyled.left, top=restyled.top,
                    lock=restyled.lock, zIndex=restyled.zIndex,
                )
        sheet.drawables = buildReplacedDrawables(sheet.drawables, {
            id(each): replace(each, drawableStyle=styles[id(each)])
            for each, _ in iterateDrawables(sheet.drawables)
            if id(each) in styles and styles[id(each)] != each.drawableStyle
        })
    return DrawableChanges(tuple(changes), tuple(skipped))


__all__ = ["applyDrawableStyle", "updateDrawableStyles"]
