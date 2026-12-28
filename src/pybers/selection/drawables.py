# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What a drawable selector matches on one sheet: its drawables and its groups' members.

A component selects a drawable by its type, `@shape`, its identifier, `#907404`, or a
table's name, and `**` reaches every group's members at any depth, as a path glob
does. An identifier is unique on its sheet, so it reaches a member at any depth too.
Each component but the last selects the groups whose members the next one reads, and
the group's conditions apply to what the last one selects.
"""

from collections.abc import Sequence
from functools import partial

from pybers.addressing.text import atMarker, idMarker
from pybers.document.sheets import Sheet
from pybers.drawable.drawables import Drawable, DrawableGroup, DrawableType
from pybers.richtext.slices import findTextOccurrences
from pybers.selection.conditions import (
    anyDepth,
    drawableScheme,
    hasPseudo,
    matchNth,
    readDrawableText,
)
from pybers.selection.resolver import matchConditions, matchName
from pybers.selection.scheme import SelectorNameMatch
from pybers.selection.selector import (
    SelectorComponent,
    SelectorGroup,
    SelectorPseudoClass,
)
from pybers.table.cells import Table

everyType: str = "drawable"


def findDrawableType(drawable: Drawable) -> DrawableType:
    """Return a drawable's type, a table's included."""
    return DrawableType.TABLE if isinstance(drawable, Table) else drawable.drawableType


def listSheetDrawables(sheet: Sheet) -> list[Drawable]:
    """Return a sheet's tables and other drawables together, back to front."""
    return sorted(
        [*sheet.tables, *sheet.drawables],
        key=lambda each: each.drawableStyle.zIndex or 0,
    )


def listMembers(drawable: Drawable) -> list[Drawable]:
    """Return a group's members back to front, none for any other drawable."""
    return list(drawable.drawables) if isinstance(drawable, DrawableGroup) else []


def listDepths(siblings: list[Drawable]) -> list[list[Drawable]]:
    """Return siblings, then the members of each group within them at every depth."""
    found = [siblings]
    for each in siblings:
        members = listMembers(each)
        if members:
            found += listDepths(members)
    return found


def matchDrawablePattern(pattern: str, drawable: Drawable) -> bool:
    """Report whether a drawable fits a pattern: `*`, a type, an identifier, a name."""
    if pattern in ("", "*"):
        return True
    if pattern.startswith(atMarker):
        wanted = pattern[len(atMarker):]
        return wanted == everyType or findDrawableType(drawable).value == wanted
    if pattern.startswith(idMarker):
        return not isinstance(drawable, Table) and (
            drawable.identifier == int(pattern[len(idMarker):])
        )
    return isinstance(drawable, Table) and matchName(
        SelectorComponent(pattern), drawable.name, SelectorNameMatch.CASELESS
    )


def matchDrawableComponent(component: SelectorComponent, drawable: Drawable) -> bool:
    """Report whether a drawable fits a component and none of its exclusions."""
    return matchDrawablePattern(component.pattern, drawable) and not any(
        matchDrawablePattern(each, drawable) for each in component.exclusions
    )


def findTypePosition(drawable: Drawable, siblings: Sequence[Drawable]) -> int:
    """Return a drawable's place among siblings of its type, counted from the back."""
    kind = findDrawableType(drawable)
    same = [each for each in siblings if findDrawableType(each) is kind]
    return next(
        position for position, each in enumerate(same, start=1) if each is drawable
    )


def matchDrawablePseudoClass(
    pseudoClass: SelectorPseudoClass, drawable: Drawable, siblings: Sequence[Drawable]
) -> bool:
    """Report whether a drawable among its siblings meets one pseudo-class."""
    text = readDrawableText(drawable)
    match pseudoClass.name:
        case "empty":
            if isinstance(drawable, Table):
                return drawable.extent is None
            return not text
        case "nth-of-type":
            assert pseudoClass.argument is not None
            return matchNth(pseudoClass.argument, findTypePosition(drawable, siblings))
        case name if name == hasPseudo:
            sought = pseudoClass.textSlice
            assert sought is not None and sought.text is not None
            return text is not None and bool(
                findTextOccurrences(text, sought.text, sought.ignoreCase)
            )
        case _:
            raise AssertionError(
                f"The parser admitted an unknown pseudo-class, {pseudoClass.name!r}."
            )


def matchSheetDrawables(
    sheet: Sheet, components: Sequence[SelectorComponent], group: SelectorGroup
) -> list[Drawable]:
    """Return each drawable on a sheet a group's components select, in order."""
    containers = [listSheetDrawables(sheet)]
    selected: list[tuple[Drawable, list[Drawable]]] = []
    for component in components:
        if component.pattern.startswith(idMarker):
            containers = [
                depth for container in containers for depth in listDepths(container)
            ]
        if component.pattern == anyDepth:
            containers = [
                depth for container in containers for depth in listDepths(container)
            ]
            selected = [
                (each, container) for container in containers for each in container
            ]
            continue
        selected = [
            (each, container) for container in containers for each in container
            if matchDrawableComponent(component, each)
        ]
        containers = [
            members for each, _ in selected if (members := listMembers(each))
        ]
    return [
        drawable for drawable, siblings in selected
        if matchConditions(
            group.conditions, drawableScheme, drawable,
            partial(matchDrawablePseudoClass, drawable=drawable, siblings=siblings),
        )
    ]


__all__ = ["findDrawableType", "matchSheetDrawables"]
