# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Removing drawables from the model: each one matched, and a group left with no member.

A group that keeps a member is fitted to those left (findings-07-drawables.md).
"""

from collections.abc import Mapping
from dataclasses import replace
from typing import TYPE_CHECKING

from pybers.drawable.changes import DrawableChange, DrawableChanges
from pybers.drawable.drawables import (
    Drawable,
    DrawableBase,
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
from pybers.errors import WriteError, composeUnsupportedRejection, nothingWritten
from pybers.selection.selector import SelectorLike
from pybers.status import PartSkip

if TYPE_CHECKING:
    from pybers.document.sheets import Document, Sheet


def validateRemovable(reference: str, drawable: DrawableOther) -> None:
    """Reject an unrecognized drawable, alone or as a group's member."""
    for each, _ in iterateDrawables([drawable]):
        if isinstance(each, DrawableUnknown):
            raise WriteError(composeUnsupportedRejection(
                f"`{reference}`", ("is" if each is drawable else "contains")
                + " a drawable pybers does not recognize", "Removing", nothingWritten,
            ))


def updateZIndexes(sheet: Sheet) -> None:
    """Count each z-index on a sheet and in its groups from one again, with no gaps."""
    styles: dict[int, DrawableStyle] = {}
    levels: list[list[Drawable]] = [[*sheet.tables, *sheet.drawables]]
    for each, _ in iterateDrawables(sheet.drawables):
        if isinstance(each, DrawableGroup):
            levels.append([*each.drawables])
    for level in levels:
        for zIndex, held in enumerate(sorted(level, key=findZIndex), start=1):
            if findZIndex(held) != zIndex:
                styles[id(held)] = replace(held.drawableStyle, zIndex=zIndex)
    applyStyles([sheet], styles)


def applyReplacements(
    sheet: Sheet,
    replacements: Mapping[int, DrawableOther | tuple[DrawableOther, ...] | None],
) -> None:
    """Make replacements on a sheet at any depth and count its order from one again."""
    remaining = buildReplacedDrawables(sheet.drawables, replacements)
    if remaining != sheet.drawables:
        sheet.drawables = remaining
        updateZIndexes(sheet)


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
        applyReplacements(sheet, removed)
    return DrawableChanges(tuple(changes), tuple(skipped))


__all__ = ["removeDrawables", "applyReplacements"]
