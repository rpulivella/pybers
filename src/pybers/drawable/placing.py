# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Where a table or a text box given no left or top sits: below those added before it.

Its place is automatic until a save, so a table above it can still grow. It is decided
here alone: a computed style reports it, and a save writes it.
"""

from collections.abc import Iterable
from dataclasses import replace
from decimal import Decimal
from math import inf
from typing import TYPE_CHECKING

from pybers.absence import UNDETERMINED
from pybers.color.colors import findShortestDecimal
from pybers.drawable.drawables import (
    AUTO,
    Drawable,
    DrawableBase,
    DrawableStyle,
    DrawableTextBox,
)
from pybers.drawable.geometry import findDrawnStyle, findStyleBounds
from pybers.table.cells import Table
from pybers.table.placement import resetRowHeight

if TYPE_CHECKING:
    from pybers.document.sheets import Sheet
    from pybers.style.typography import DocumentStyles

# The space between a drawable given no place and the one above it, one row.
drawableGap: float = resetRowHeight


def findBottom(
    drawable: Drawable, style: DrawableStyle, styles: DocumentStyles | None
) -> float | None:
    """Return how far down a drawable's place reaches, None for one given no place.

    An automatic height takes what its rows state or default to, and as drawn only
    where that would leave under half the gap below it. A document is then saved alike
    on a machine without its fonts, unless its text needs the room.
    """
    if style.top is None:
        return None
    top = style.top
    if style.height is AUTO:
        drawn = UNDETERMINED if styles is None else (
            findDrawnStyle(drawable, styles).height
        )
        height = (
            drawable._placement.heightReservedFind(drawable._rowIdentities)
            if isinstance(drawable, Table) else Decimal(resetRowHeight)
        )
        if isinstance(drawn, Decimal) and drawn > height + Decimal(drawableGap) / 2:
            height = drawn
        width = style.width if isinstance(style.width, Decimal) else Decimal(0)
        style = replace(style, width=width, height=height)
    bounds = findStyleBounds(style)
    return float(top if bounds is None else bounds.bottom)


def isPlaceAutomatic(drawable: Drawable) -> bool:
    """Report whether a table or a text box leaves its left or its top to its sheet."""
    style = drawable.drawableStyle
    # An image, a line or a part pybers does not read is only ever placed by its file.
    if isinstance(drawable, DrawableBase) and not isinstance(drawable, DrawableTextBox):
        return False
    return style.left is None or style.top is None


def findAutomaticPlaces(sheet: Sheet) -> dict[int, DrawableStyle]:
    """Return each unplaced drawable's style with its left and top, by its `id`.

    Each sits below every one behind it, those its sheet held when it was added.
    """
    drawables: Iterable[Drawable] = (*sheet.tables, *sheet.drawables)
    ordered = sorted(
        ((each, each.drawableStyle) for each in drawables),
        key=lambda pair: inf if pair[1].zIndex is None else pair[1].zIndex,
    )
    places: dict[int, DrawableStyle] = {}
    # Measuring text is slow, and only what sits behind an unplaced drawable moves it.
    unplaced = [
        order for order, (each, _) in enumerate(ordered) if isPlaceAutomatic(each)
    ]
    last = unplaced[-1] if unplaced else -1
    free = 0.0
    for order, (each, style) in enumerate(ordered[:last + 1]):
        if isPlaceAutomatic(each):
            style = places[id(each)] = replace(
                style, left=Decimal(0) if style.left is None else style.left,
                top=findShortestDecimal(free) if style.top is None else style.top,
            )
        if order == last:
            break
        bottom = findBottom(
            each, style, None if sheet.document is None else sheet.document.styles
        )
        if bottom is not None:
            free = max(free, bottom + drawableGap)
    return places


def findPlacedStyle(sheet: Sheet | None, drawable: Drawable) -> DrawableStyle:
    """Return the style of a drawable of a sheet with its place, stated or automatic."""
    style = drawable.drawableStyle
    if sheet is None or not isPlaceAutomatic(drawable):
        return style
    return findAutomaticPlaces(sheet)[id(drawable)]


def applyAutomaticPlaces(sheet: Sheet) -> None:
    """State the place of every drawable given none, as a file must."""
    places = findAutomaticPlaces(sheet)
    if not places:
        return
    for table in sheet.tables:
        if id(table) in places:
            placed = places[id(table)]
            table._placement.drawableStyle = replace(
                table._placement.drawableStyle, left=placed.left, top=placed.top
            )
    sheet.drawables = tuple(
        replace(each, drawableStyle=places[id(each)]) if id(each) in places else each
        for each in sheet.drawables
    )


__all__ = [
    "applyAutomaticPlaces", "findAutomaticPlaces", "findBottom",
    "findPlacedStyle",
]
