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

from pybers.color.colors import findShortestDecimal
from pybers.drawable.drawables import (
    AUTO,
    Drawable,
    DrawableBase,
    DrawableStyle,
    DrawableTextBox,
)
from pybers.drawable.geometry import findStyleBounds
from pybers.table.placement import resetRowHeight

if TYPE_CHECKING:
    from pybers.document.sheets import Sheet

# The space between a drawable given no place and the one above it, one row.
drawableGap: float = resetRowHeight
# An estimate of automatic height: `126` lays out one line of `pybers-prose` at 23.7.
lineHeight: float = 16.0
paddingHeight: float = 8.0


def findBottom(drawable: Drawable, style: DrawableStyle) -> float | None:
    """Return a drawable's bottom edge in a style, estimated from its lines if auto.

    None is returned for one given no place.
    """
    bounds = findStyleBounds(style)
    if bounds is not None:
        return float(bounds.bottom)
    if style.top is None:
        return None
    if style.height is AUTO and isinstance(drawable, DrawableTextBox):
        return float(style.top) + paddingHeight + lineHeight * len(
            drawable.richText.paragraphs
        )
    return float(style.top)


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
    free = 0.0
    for each, style in ordered:
        if isPlaceAutomatic(each):
            style = places[id(each)] = replace(
                style, left=Decimal(0) if style.left is None else style.left,
                top=findShortestDecimal(free) if style.top is None else style.top,
            )
        bottom = findBottom(each, style)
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
