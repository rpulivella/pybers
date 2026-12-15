# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A drawable style's text form, the CSS declarations `pybers show` prints.

A property at its initial value is omitted, and `z-index` prints on the drawable's own
line instead, since the order states where a drawable sits rather than how it looks.
The box and the border print as a cell's do (docs/cli-design.md).
"""

from collections.abc import Iterator
from decimal import Decimal

from pybers.drawable.drawables import AUTO, DrawableStyle
from pybers.style.cells import CellStyle
from pybers.style.strokes import formatStroke
from pybers.style.text import formatCellStyle
from pybers.style.typographytext import formatPoints

noRotation: Decimal = Decimal(0)
noScale: tuple[Decimal, Decimal] = (Decimal(1), Decimal(1))
fullOpacity: Decimal = Decimal(1)
autoKeyword: str = "auto"


def formatLength(length: Decimal | AUTO) -> str:
    """Return a length in points, or `auto` for a text box sized to its text."""
    return autoKeyword if length is AUTO else formatPoints(length)


def iterateDeclarations(style: DrawableStyle) -> Iterator[str]:
    """Yield each declaration a style states beyond its initial values, frame first."""
    for name, length in (
        ("left", style.left), ("top", style.top),
        ("width", style.width), ("height", style.height),
    ):
        if length is not None:
            yield f"{name}: {formatLength(length)}"
    if style.rotate is not None and style.rotate != noRotation:
        yield f"rotate: {style.rotate.normalize():f}deg"
    if style.scale is not None and style.scale != noScale:
        yield "scale: " + " ".join(f"{each.normalize():f}" for each in style.scale)
    if style.opacity is not None and style.opacity != fullOpacity:
        yield f"opacity: {(style.opacity * 100).normalize():f}%"
    if style.lock:
        yield "lock: yes"
    if style.aspectRatioLock:
        yield "aspect-ratio-lock: yes"
    box = formatCellStyle(CellStyle(
        background=style.background, padding=style.padding,
        verticalAlign=style.verticalAlign, textWrap=style.textWrap,
    ))
    if box:
        yield box
    if style.border is not None:
        yield f"border: {formatStroke(style.border)}"
    markers = (("marker-start", style.markerStart), ("marker-end", style.markerEnd))
    for name, marker in markers:
        if marker is not None:
            yield f"{name}: {marker}"


def formatDrawableStyle(style: DrawableStyle) -> str:
    """Return a drawable style as CSS declarations, `left: 540pt; top: 40pt`."""
    return "; ".join(iterateDeclarations(style))


__all__ = ["formatDrawableStyle"]
