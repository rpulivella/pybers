# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A drawable style's text form, the CSS declarations `pybers show` prints.

Parsing rejects only text it cannot read. Whether Numbers offers a value is decided by
`validateDrawableStyle`, which a script's `DrawableStyle` reaches too.

A property at its initial value is omitted, and `z-index` prints on the drawable's own
line instead, since the order states where a drawable sits rather than how it looks.
The box and the border print as a cell's do (docs/cli-design.md).
"""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, fields
from decimal import Decimal, InvalidOperation
from typing import Any

from pybers.absence import UNDETERMINED
from pybers.drawable.drawables import (
    AUTO,
    DrawableStyle,
    DrawableViewBox,
    applyBox,
    drawableStyleProperties,
    positionFields,
)
from pybers.errors import PybersError, composeRejection
from pybers.format.text import formatBoolean, formatSettingName
from pybers.style.cells import CellStyle, CellStyleProperty
from pybers.style.strokes import formatStroke, parseStroke
from pybers.style.text import (
    formatCellStyle,
    parseBoolean,
    parseCellStyle,
    parseLength,
    readDeclarations,
)
from pybers.style.typography import INITIAL
from pybers.style.typographytext import formatPoints

noRotation: Decimal = Decimal(0)
noScale: tuple[Decimal, Decimal] = (Decimal(1), Decimal(1))
fullOpacity: Decimal = Decimal(1)
autoKeyword: str = "auto"
anglePattern: re.Pattern[str] = re.compile(r"(-?\d+(?:\.\d+)?)deg")
unknownKeyword: str = "unknown"
noneKeyword: str = "none"
viewBoxPattern: re.Pattern[str] = re.compile(
    r"xywh\(\s*(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*\)"
)
viewBoxFields: tuple[str, ...] = tuple(each.name for each in fields(DrawableViewBox))
# Every property's CSS name by its field, in the order `formatDrawableStyle` prints.
cssNames: frozendict[str, str] = frozendict({
    each: formatSettingName(each) for each in drawableStyleProperties
})
boxFields: frozenset[str] = frozenset(each.fieldName for each in CellStyleProperty)


class DrawableStyleError(PybersError, ValueError):
    """A drawable style's text that does not read, stating which declaration and why."""


def formatLength(length: Decimal | AUTO) -> str:
    """Return a length in points, or `auto` for an auto-sized text box."""
    return autoKeyword if length is AUTO else formatPoints(length)


def formatCoordinate(coordinate: Decimal) -> str:
    """Return a place in points written out in full, never as an exponent."""
    return f"{coordinate.normalize():f}pt"


def formatOpacity(opacity: Decimal) -> str:
    """Return an opacity from 0 to 1 as the percentage `show` prints, `72%`."""
    return f"{(opacity * 100).normalize():f}%"


# The two forms of an opacity, as a rejection and a selector's fix both state them.
opacityForms: str = "a number from 0 to 1 or a percentage from 0% to 100%"


def parseOpacity(text: str) -> Decimal:
    """Return the opacity `0.72` or `72%` states, as CSS `opacity` reads both."""
    percent = text.endswith("%")
    try:
        number = Decimal(text.removesuffix("%"))
    except InvalidOperation as exc:
        raise ValueError(text) from exc
    if not number.is_finite():
        raise ValueError(text)
    return number / 100 if percent else number


def formatViewBox(viewBox: DrawableViewBox | INITIAL) -> str:
    """Return an image's crop as CSS `xywh()` in its own points, or `none` uncropped."""
    if viewBox is INITIAL:
        return noneKeyword
    assert isinstance(viewBox, DrawableViewBox)
    return "xywh(" + " ".join(
        formatCoordinate(getattr(viewBox, each)) for each in viewBoxFields
    ) + ")"


def parseViewBox(text: str) -> DrawableViewBox | INITIAL:
    """Return an image's crop from `xywh(10pt 20pt 300pt 200pt)`, or `none`."""
    if text == noneKeyword:
        return INITIAL
    found = viewBoxPattern.fullmatch(text)
    if found is None:
        raise DrawableStyleError(composeRejection(
            f"The object-view-box {text!r}", "is incomplete",
            "Write it as `xywh(10pt 20pt 300pt 200pt)`, or `none` to uncrop",
        ))
    return DrawableViewBox(*(
        parseLength(each, "object-view-box", fix="Write it as `72pt`")
        for each in found.groups()
    ))


def parseFrameLength(text: str, name: str) -> Decimal | AUTO:
    """Return a frame length in points, a size allowing `auto`."""
    if name in ("width", "height") and text == autoKeyword:
        return AUTO
    return parseLength(text, name, fix="Write it as `72pt`")


def parseAngle(text: str) -> Decimal:
    """Return an angle in degrees from `15deg`."""
    found = anglePattern.fullmatch(text)
    if found is None:
        raise DrawableStyleError(composeRejection(
            f"The rotate {text!r}", "is not an angle in degrees", "Write it as `15deg`"
        ))
    return Decimal(found[1])


def parseScale(text: str) -> tuple[Decimal, Decimal]:
    """Return a scale from one number or two, `-1 1`, `1 -1` or `1`."""
    try:
        scales = [Decimal(each) for each in text.split()]
    except InvalidOperation:
        scales = []
    if len(scales) == 1:
        scales *= 2
    if len(scales) != 2:
        raise DrawableStyleError(composeRejection(
            f"The scale {text!r}", "is not one number or two",
            "Write it as `-1 1` to flip horizontally, or `1` for none",
        ))
    return scales[0], scales[1]


def parseZIndex(text: str) -> int:
    """Return a place in the order from a whole number."""
    try:
        return int(text)
    except ValueError as exc:
        raise DrawableStyleError(composeRejection(
            f"The z-index {text!r}", "is not a whole number",
            "Write it as `1` for the back",
        )) from exc


def formatPosition(position: Decimal | UNDETERMINED) -> str:
    """Return where a sheet shows a drawable, `unknown` where nothing states it."""
    return unknownKeyword if position is UNDETERMINED else formatCoordinate(position)


def parsePlace(text: str, name: str) -> Decimal:
    """Return a place or a natural size in points."""
    return parseLength(text, name, fix="Write it as `72pt`")


def parseOpacityDeclaration(text: str, name: str) -> Decimal:
    """Return an opacity, rejecting text that is neither of its two forms."""
    try:
        return parseOpacity(text)
    except ValueError as exc:
        raise DrawableStyleError(composeRejection(
            f"The {name} {text!r}", f"is not {opacityForms}",
            "Write it as `0.72` or `72%`",
        )) from exc


@dataclass(frozen=True, slots=True)
class DrawablePropertyText:
    """How one property is written and read as text, and the value `show` omits."""

    formatter: Callable[[Any], str]
    parser: Callable[[str, str], Any]
    initial: object = None


frameText: DrawablePropertyText = DrawablePropertyText(formatLength, parseFrameLength)
positionText: DrawablePropertyText = DrawablePropertyText(formatPosition, parsePlace)
naturalText: DrawablePropertyText = DrawablePropertyText(formatPoints, parsePlace)
booleanText: DrawablePropertyText = DrawablePropertyText(
    formatBoolean, lambda text, name: parseBoolean(text, name, DrawableStyleError),
    initial=False,
)
markerText: DrawablePropertyText = DrawablePropertyText(str, lambda text, name: text)
writtenTexts: frozendict[str, DrawablePropertyText] = frozendict({
    "left": frameText, "top": frameText, "width": frameText, "height": frameText,
    **dict.fromkeys(positionFields, positionText),
    "contentWidth": positionText, "contentHeight": positionText,
    "objectViewBox": DrawablePropertyText(
        formatViewBox, lambda text, name: parseViewBox(text)
    ),
    "naturalWidth": naturalText, "naturalHeight": naturalText,
    "rotate": DrawablePropertyText(
        lambda angle: f"{angle.normalize():f}deg", lambda text, name: parseAngle(text),
        initial=noRotation,
    ),
    "scale": DrawablePropertyText(
        lambda scale: " ".join(f"{each.normalize():f}" for each in scale),
        lambda text, name: parseScale(text), initial=noScale,
    ),
    "zIndex": DrawablePropertyText(str, lambda text, name: parseZIndex(text)),
    "opacity": DrawablePropertyText(
        formatOpacity, parseOpacityDeclaration, initial=fullOpacity
    ),
    "lock": booleanText, "aspectRatioLock": booleanText,
    "border": DrawablePropertyText(formatStroke, lambda text, name: parseStroke(text)),
    "markerStart": markerText, "markerEnd": markerText,
})
# Read by every property, so one declared without its text fails as pybers is imported.
propertyTexts: frozendict[str, DrawablePropertyText] = frozendict({
    each: writtenTexts[each] for each in drawableStyleProperties
    if each not in boxFields
})


def iterateDeclarations(style: DrawableStyle) -> Iterator[str]:
    """Yield each declaration a style states beyond its initial values, frame first."""
    for field, name in cssNames.items():
        value = getattr(style, field)
        if value is None or field == "zIndex":
            continue
        if field in boxFields:
            yield formatCellStyle(CellStyle(**{field: value}))
        elif value != propertyTexts[field].initial:
            yield f"{name}: {propertyTexts[field].formatter(value)}"


def parseDrawableStyle(text: str) -> DrawableStyle:
    """Return the drawable style CSS declarations specify, as `pybers show` prints one.

    `left: 72pt; rotate: 15deg; opacity: 72%`. The box properties read as a cell's do.
    """
    stated = readDeclarations(
        text, tuple(cssNames.values()), DrawableStyleError, "a drawable style property"
    )
    box = parseCellStyle("; ".join(
        f"{cssNames[each]}: {stated[cssNames[each]]}"
        for each in cssNames if each in boxFields and cssNames[each] in stated
    )) if any(cssNames[each] in stated for each in boxFields) else None
    style = DrawableStyle(**{
        field: each.parser(stated[cssNames[field]], cssNames[field])
        for field, each in propertyTexts.items() if cssNames[field] in stated
    })
    return style if box is None else applyBox(style, box)


def formatDrawableStyle(style: DrawableStyle) -> str:
    """Return a drawable style as CSS declarations, `left: 540pt; top: 40pt`."""
    return "; ".join(iterateDeclarations(style))


__all__ = [
    "cssNames", "DrawableStyleError", "formatDrawableStyle", "formatOpacity",
    "opacityForms", "parseDrawableStyle", "parseOpacity",
]
