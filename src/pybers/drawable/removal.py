# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Removing drawables from the model: each one matched, and a group left with no member.

A group that keeps a member also keeps its stored frame, as Numbers keeps it
(findings-07-drawables.md).
"""

from dataclasses import replace
from typing import TYPE_CHECKING

from pybers.drawable.changes import DrawableChange, DrawableChanges
from pybers.drawable.drawables import (
    Drawable,
    DrawableBase,
    DrawableChart,
    DrawableGroup,
    DrawableOther,
    DrawableShape,
    DrawableStyle,
    DrawableTextBox,
    DrawableUnknown,
    iterateDrawables,
)
from pybers.drawable.update import (
    applyStyles,
    buildReplacedDrawables,
    findDrawableGroups,
    findZIndex,
    selectWholeDrawables,
    validateUnlocked,
)
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.selection.selector import SelectorLike
from pybers.status import PartSkip

if TYPE_CHECKING:
    from pybers.document.sheets import Document, Sheet


def validateRemovable(reference: str, drawable: DrawableOther) -> None:
    """Reject a chart or an unrecognized drawable, alone or as a group's member."""
    for each, _ in iterateDrawables([drawable]):
        if isinstance(each, DrawableChart | DrawableUnknown):
            raise WriteError(composeRejection(
                f"`{reference}`", ("is" if each is drawable else "contains")
                + (" a chart" if isinstance(each, DrawableChart)
                   else " a drawable pybers does not recognize")
                + ". Removing one is not supported", notDone=nothingWritten,
            ))


def updateZIndexes(sheet: Sheet) -> None:
    """Count each z-index on a sheet and in its groups from one again, with no gaps."""
    styles: dict[int, DrawableStyle] = {}
    levels: list[list[Drawable]] = [[*sheet.tables, *sheet.drawables]]
    for each, _ in iterateDrawables(sheet.drawables):
        if isinstance(each, DrawableGroup):
            levels.append([*each.members])
    for level in levels:
        for zIndex, held in enumerate(sorted(level, key=findZIndex), start=1):
            if findZIndex(held) != zIndex:
                styles[id(held)] = replace(held.drawableStyle, zIndex=zIndex)
    applyStyles([sheet], styles)


def removeDrawables(document: Document, selector: SelectorLike) -> DrawableChanges:
    """Remove every drawable a selector matches except tables."""
    targets, skipped = selectWholeDrawables(document, selector)
    groups = findDrawableGroups(document.sheets)
    changes: list[DrawableChange] = []
    removed: dict[int, None] = {}
    for _, drawable, reference in targets:
        if not isinstance(drawable, DrawableBase):
            skipped.append(PartSkip(
                str(reference), "is a table, and removing one is not supported"
            ))
            continue
        validateRemovable(str(reference), drawable)
        validateUnlocked(str(reference), drawable, groups[id(drawable)])
        removed[id(drawable)] = None
        changes.append(DrawableChange(
            reference, drawable.drawableStyle, None,
            drawable.richText if isinstance(drawable, DrawableTextBox | DrawableShape)
            else None,
        ))
    for sheet in document.sheets:
        remaining = buildReplacedDrawables(sheet.drawables, removed)
        if remaining != sheet.drawables:
            sheet.drawables = remaining
            updateZIndexes(sheet)
    return DrawableChanges(tuple(changes), tuple(skipped))


__all__ = ["removeDrawables"]
