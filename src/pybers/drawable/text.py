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
from collections.abc import Iterator
from decimal import Decimal, InvalidOperation
from typing import Any

from pybers.absence import UNDETERMINED
from pybers.drawable.drawables import (
    AUTO,
    DrawableStyle,
    DrawableViewBox,
    applyBox,
    positionFields,
)
from pybers.errors import PybersError, composeRejection
from pybers.format.text import formatBoolean
from pybers.style.cells import CellStyleProperty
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
boxProperties: tuple[str, ...] = tuple(each.value for each in CellStyleProperty)
positionProperties: tuple[str, ...] = (
    "left-edge", "top-edge", "right-edge", "bottom-edge", "center-x", "center-y",
)
unknownKeyword: str = "unknown"
noneKeyword: str = "none"
viewBoxPattern: re.Pattern[str] = re.compile(
    r"xywh\(\s*(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*\)"
)
viewBoxFields: tuple[str, ...] = ("x", "y", "width", "height")
# Every declaration `formatDrawableStyle` prints, and `z-index`, in the order it prints.
drawableProperties: tuple[str, ...] = (
    "left", "top", "width", "height", *positionProperties, "object-view-box",
    "natural-width", "natural-height", "rotate", "scale", "z-index",
    "opacity", "lock",
    "aspect-ratio-lock", *boxProperties, "border", "marker-start", "marker-end",
)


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


def iterateDeclarations(style: DrawableStyle) -> Iterator[str]:
    """Yield each declaration a style states beyond its initial values, frame first."""
    for name, length in (
        ("left", style.left), ("top", style.top),
        ("width", style.width), ("height", style.height),
    ):
        if length is not None:
            yield f"{name}: {formatLength(length)}"
    for name, field in zip(positionProperties, positionFields, strict=True):
        position = getattr(style, field)
        if position is not None:
            yield f"{name}: " + (
                unknownKeyword if position is UNDETERMINED
                else formatCoordinate(position)
            )
    if style.objectViewBox is not None:
        yield f"object-view-box: {formatViewBox(style.objectViewBox)}"
    for name, natural in (
        ("natural-width", style.naturalWidth), ("natural-height", style.naturalHeight),
    ):
        if natural is not None:
            yield f"{name}: {formatPoints(natural)}"
    if style.rotate is not None and style.rotate != noRotation:
        yield f"rotate: {style.rotate.normalize():f}deg"
    if style.scale is not None and style.scale != noScale:
        yield "scale: " + " ".join(f"{each.normalize():f}" for each in style.scale)
    if style.opacity is not None and style.opacity != fullOpacity:
        yield f"opacity: {formatOpacity(style.opacity)}"
    if style.lock:
        yield f"lock: {formatBoolean(style.lock)}"
    if style.aspectRatioLock:
        yield f"aspect-ratio-lock: {formatBoolean(style.aspectRatioLock)}"
    box = formatCellStyle(style.box)
    if box:
        yield box
    if style.border is not None:
        yield f"border: {formatStroke(style.border)}"
    markers = (("marker-start", style.markerStart), ("marker-end", style.markerEnd))
    for name, marker in markers:
        if marker is not None:
            yield f"{name}: {marker}"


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


def parseDrawableStyle(text: str) -> DrawableStyle:
    """Return the drawable style CSS declarations specify, as `pybers show` prints one.

    `left: 72pt; rotate: 15deg; opacity: 72%`. The box properties read as a cell's do.
    """
    stated = readDeclarations(
        text, drawableProperties, DrawableStyleError, "a drawable style property"
    )
    box = parseCellStyle("; ".join(
        f"{name}: {value}" for name, value in stated.items() if name in boxProperties
    )) if any(name in boxProperties for name in stated) else None
    try:
        opacity = (
            None if "opacity" not in stated else parseOpacity(stated["opacity"])
        )
    except ValueError as exc:
        raise DrawableStyleError(composeRejection(
            f"The opacity {stated['opacity']!r}", f"is not {opacityForms}",
            "Write it as `0.72` or `72%`",
        )) from exc
    frame = {
        name: parseFrameLength(stated[name], name)
        for name in ("left", "top", "width", "height") if name in stated
    }
    left, top = frame.get("left"), frame.get("top")
    assert left is not AUTO and top is not AUTO
    position: dict[str, Any] = {
        field: parseLength(stated[name], name, fix="Write it as `72pt`")
        for name, field in zip(positionProperties, positionFields, strict=True)
        if name in stated
    }
    natural: dict[str, Any] = {
        field: parseLength(stated[name], name, fix="Write it as `72pt`")
        for name, field in (
            ("natural-width", "naturalWidth"), ("natural-height", "naturalHeight"),
        )
        if name in stated
    }
    style = DrawableStyle(
        **position,
        left=left, top=top, width=frame.get("width"), height=frame.get("height"),
        rotate=None if "rotate" not in stated else parseAngle(stated["rotate"]),
        scale=None if "scale" not in stated else parseScale(stated["scale"]),
        zIndex=None if "z-index" not in stated else parseZIndex(stated["z-index"]),
        lock=None if "lock" not in stated else parseBoolean(
            stated["lock"], "lock", DrawableStyleError
        ),
        aspectRatioLock=None if "aspect-ratio-lock" not in stated else parseBoolean(
            stated["aspect-ratio-lock"], "aspect-ratio-lock", DrawableStyleError
        ),
        opacity=opacity,
        border=None if "border" not in stated else parseStroke(stated["border"]),
        markerStart=stated.get("marker-start"),
        markerEnd=stated.get("marker-end"),
        objectViewBox=None if "object-view-box" not in stated
        else parseViewBox(stated["object-view-box"]),
        **natural,
    )
    return style if box is None else applyBox(style, box)


def formatDrawableStyle(style: DrawableStyle) -> str:
    """Return a drawable style as CSS declarations, `left: 540pt; top: 40pt`."""
    return "; ".join(iterateDeclarations(style))


__all__ = [
    "DrawableStyleError", "formatDrawableStyle", "formatOpacity", "parseDrawableStyle",
    "opacityForms", "parseOpacity",
]
