# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Grouping drawables into one new group, and ungrouping a group, in the model.

A group takes its frontmost member's place, and ungrouping puts each member where it is
drawn, the group's rotation and flip its own (findings-07-drawables.md).
"""

from dataclasses import replace
from typing import TYPE_CHECKING

from pybers.addressing.reference import DrawableReference
from pybers.drawable.changes import DrawableChange, DrawableChanges
from pybers.drawable.drawables import (
    DrawableBase,
    DrawableChart,
    DrawableGroup,
    DrawableOther,
    DrawableStyle,
    DrawableUnknown,
)
from pybers.drawable.geometry import (
    applyGroupTransform,
    findMembersBounds,
    resolveGroupFrame,
)
from pybers.drawable.removal import applyReplacements
from pybers.drawable.textbox import buildIdentifier
from pybers.drawable.update import (
    findDrawableGroups,
    findZIndex,
    selectWholeDrawables,
    validateUnlocked,
)
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.selection.drawables import findDrawableType
from pybers.selection.selector import SelectorLike

if TYPE_CHECKING:
    from pybers.document.sheets import Document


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
    if findMembersBounds(members) is None:
        raise WriteError(composeRejection(
            f"`{selector}`", "matches an auto-sized text box, which pybers cannot "
            "group", notDone=nothingWritten,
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


def removeGroup(document: Document, selector: SelectorLike) -> DrawableChanges:
    """Ungroup every group a selector matches, each member kept where it is drawn."""
    targets, skipped = selectWholeDrawables(document, selector)
    holders = findDrawableGroups(document.sheets)
    changes: list[DrawableChange] = []
    for sheet, drawable, reference in targets:
        if not isinstance(drawable, DrawableGroup):
            raise WriteError(composeRejection(
                f"`{reference}`",
                f"is a {findDrawableType(drawable).noun}, not a group",
                notDone=nothingWritten,
            ))
        validateUnlocked(str(reference), drawable, holders[id(drawable)])
        placed: list[DrawableOther] = []
        for each in sorted(drawable.members, key=findZIndex):
            style = applyGroupTransform(drawable.drawableStyle, each.drawableStyle)
            if style is None:
                raise WriteError(composeRejection(
                    f"`{reference}`", "holds an auto-sized text box, which pybers "
                    "cannot ungroup",
                    notDone=nothingWritten,
                ))
            placed.append(replace(
                each, drawableStyle=replace(style, zIndex=findZIndex(drawable))
            ))
        applyReplacements(sheet, {id(drawable): tuple(placed)})
        changes.append(DrawableChange(reference, drawable.drawableStyle, None))
    return DrawableChanges(tuple(changes), tuple(skipped))


__all__ = ["addGroup", "removeGroup"]
