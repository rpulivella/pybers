# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Grouping drawables into one new group, and ungrouping a group, in the model.

A group takes its frontmost member's place, and ungrouping puts each member where it is
drawn, the group's rotation and flip its own (findings-07-drawables.md).
"""

from dataclasses import replace
from typing import TYPE_CHECKING

from pybers.addressing.reference import DrawableReference, SheetReference
from pybers.drawable.changes import DrawableChange, DrawableChanges
from pybers.drawable.drawables import (
    DrawableBase,
    DrawableChart,
    DrawableGroup,
    DrawableOther,
    DrawableStyle,
    DrawableUnknown,
    iterateDrawables,
)
from pybers.drawable.geometry import (
    applyGroupTransform,
    findMembersCorner,
    removeGroupTransform,
    resolveGroupFrame,
)
from pybers.drawable.removal import applyReplacements
from pybers.drawable.textbox import buildIdentifier
from pybers.drawable.update import (
    buildReplacedDrawables,
    findDrawableGroups,
    findZIndex,
    selectWholeDrawables,
    validateUnlocked,
)
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.selection.drawables import findDrawableType
from pybers.selection.selector import SelectorLike
from pybers.status import PartSkip

if TYPE_CHECKING:
    from pybers.document.sheets import Document, Sheet


def addGroup(document: Document, selector: SelectorLike) -> DrawableChanges:
    """Join every drawable a selector matches into a new group at the frontmost's place.

    The matches must share a sheet and a level, and none may be a table, a chart or
    locked, as Numbers declines those (findings-07-drawables.md).
    """
    targets, skipped = selectWholeDrawables(document, selector)
    holders = findDrawableGroups(document.sheets)
    members: list[DrawableOther] = []
    for _, drawable, reference in targets:
        if not isinstance(drawable, DrawableBase) or isinstance(
            drawable, DrawableChart | DrawableUnknown
        ):
            raise WriteError(composeRejection(
                f"`{reference}`",
                f"is a {findDrawableType(drawable).noun}, which Numbers does not group",
                notDone=nothingWritten,
            ))
        validateUnlocked(str(reference), drawable, holders[id(drawable)])
        members.append(drawable)
    if len(members) < 2:
        raise WriteError(composeRejection(
            f"`{selector}`", "matches one drawable, and a group needs two or more",
            notDone=nothingWritten,
        ))
    sheets = {id(sheet) for sheet, _, _ in targets}
    levels = {tuple(map(id, holders[id(each)][-1:])) for each in members}
    if len(sheets) > 1 or len(levels) > 1:
        raise WriteError(composeRejection(
            f"`{selector}`", "matches drawables in different groups or sheets, and a "
            "group's members must all be on the same sheet", notDone=nothingWritten,
        ))
    if findMembersCorner(members) is None:
        raise WriteError(composeRejection(
            f"`{selector}`", "matches a text box with no place yet",
            "Provide its `top`, or save the document first", nothingWritten,
        ))
    sheet = targets[0][0]
    ordered = sorted(members, key=findZIndex)
    group = resolveGroupFrame(DrawableGroup(
        DrawableStyle(
            left=0, top=0, width=0, height=0, zIndex=findZIndex(ordered[-1])
        ),
        tuple(
            replace(each, drawableStyle=replace(each.drawableStyle, zIndex=place))
            for place, each in enumerate(ordered, start=1)
        ),
        identifier=buildIdentifier(document),
    ))
    applyReplacements(sheet, {id(ordered[-1]): group} | dict.fromkeys(
        map(id, ordered[:-1])
    ))
    assert group.identifier is not None
    reference = DrawableReference(sheet.name, group.identifier)
    return DrawableChanges(
        (DrawableChange(reference, DrawableStyle(), group.drawableStyle),),
        tuple(skipped),
    )


def findDestination(
    document: Document, destination: SelectorLike
) -> tuple[Sheet, DrawableGroup | None]:
    """Return the sheet a destination selects, and the group within it if it is one."""
    found = document.select(destination)
    if len(found) == 1 and isinstance(found[0], SheetReference):
        return document.sheet(found[0].name), None
    if len(found) == 1 and isinstance(found[0], DrawableReference):
        sheet = document.sheet(found[0].sheetName)
        group = sheet.drawable(found[0])
        if isinstance(group, DrawableGroup):
            return sheet, group
    raise WriteError(composeRejection(
        f"`{destination}`", "is neither a sheet nor a group", notDone=nothingWritten
    ))


def findGroup(sheet: Sheet, identifier: int | None) -> DrawableGroup:
    """Return a sheet's group by its identifier, as it stands after an earlier move."""
    found = sheet.drawable(f"#{identifier}")
    assert isinstance(found, DrawableGroup)
    return found


def moveDrawables(
    document: Document, selector: SelectorLike, destination: SelectorLike
) -> DrawableChanges:
    """Move every drawable a selector matches into a sheet or a group, in its position.

    One leaving a group takes that group's place on the sheet, one joining a group goes
    to its front, and a group left empty goes, as Numbers removes one.
    """
    sheet, into = findDestination(document, destination)
    targets, skipped = selectWholeDrawables(document, selector)
    changes: list[DrawableChange] = []
    for held, matched, reference in reversed(targets) if into is None else targets:
        # By identifier, since an earlier move rebuilds the group still holding it.
        drawable = (
            held.drawable(f"#{matched.identifier}")
            if isinstance(matched, DrawableBase) and matched.identifier is not None
            else matched
        )
        if held is not sheet:
            raise WriteError(composeRejection(
                f"`{reference}`", f"is on another sheet than `{destination}`, and a "
                "drawable moves only within its sheet", notDone=nothingWritten,
            ))
        if not isinstance(drawable, DrawableBase) or into is not None and isinstance(
            drawable, DrawableChart | DrawableUnknown
        ):
            raise WriteError(composeRejection(
                f"`{reference}`",
                f"is a {findDrawableType(drawable).noun}, which Numbers does not group",
                notDone=nothingWritten,
            ))
        holders = findDrawableGroups(document.sheets)[id(drawable)]
        validateUnlocked(str(reference), drawable, holders)
        if into is not None and drawable.identifier in {
            each.identifier
            for each, _ in iterateDrawables((findGroup(sheet, into.identifier),))
        }:
            raise WriteError(composeRejection(
                f"`{reference}`", "cannot move into itself", notDone=nothingWritten
            ))
        if (holders[-1].identifier if holders else None) == (
            into.identifier if into is not None else None
        ):
            skipped.append(PartSkip(str(reference), "is already there"))
            continue
        style: DrawableStyle | None = drawable.drawableStyle
        for group in reversed(holders):
            assert style is not None
            style = applyGroupTransform(group.drawableStyle, style)
        if style is None:
            raise WriteError(composeRejection(
                f"`{reference}`", "is an auto-sized text box in a rotated or flipped "
                "group, which pybers cannot move", notDone=nothingWritten,
            ))
        before = drawable.drawableStyle
        if into is None:
            outer = holders[0]
            left = buildReplacedDrawables((outer,), {id(drawable): None})
            moved = replace(
                drawable, drawableStyle=replace(style, zIndex=findZIndex(outer))
            )
            applyReplacements(sheet, {id(outer): (*left, moved)})
        else:
            applyReplacements(sheet, {id(drawable): None})
            group = findGroup(sheet, into.identifier)
            placed: DrawableStyle | None = style
            for each in (*findDrawableGroups(document.sheets)[id(group)], group):
                assert placed is not None
                placed = removeGroupTransform(each, placed)
            if placed is None:
                raise WriteError(composeRejection(
                    f"`{destination}`", "is a rotated or flipped group, and pybers "
                    "cannot place an auto-sized text box in one",
                    notDone=nothingWritten,
                ))
            moved = replace(drawable, drawableStyle=replace(
                placed, zIndex=len(group.drawables) + 1
            ))
            applyReplacements(sheet, {id(group): resolveGroupFrame(
                replace(group, drawables=(*group.drawables, moved))
            )})
        changes.append(DrawableChange(reference, before, moved.drawableStyle))
    return DrawableChanges(tuple(changes), tuple(skipped))


__all__ = ["addGroup", "moveDrawables"]
