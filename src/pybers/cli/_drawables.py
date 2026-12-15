# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What `pybers show` prints for a drawable's type and order: its label, count and z-index.
"""

from collections import Counter
from collections.abc import Sequence

import pybers
from pybers.cli._report import formatCountShown

# Each type's label on a part's line, and its plural where a sheet's line counts it.
drawableLabels: dict[pybers.DrawableType, tuple[str, str]] = {
    pybers.DrawableType.TEXT_BOX: ("Text box", "text boxes"),
    pybers.DrawableType.SHAPE: ("Shape", "shapes"),
    pybers.DrawableType.IMAGE: ("Image", "images"),
    pybers.DrawableType.LINE: ("Line", "lines"),
    pybers.DrawableType.GROUP: ("Group", "groups"),
    pybers.DrawableType.CHART: ("Chart", "charts"),
    pybers.DrawableType.UNKNOWN: ("Drawable", "drawables"),
}

type ReferencedDrawable = tuple[pybers.DrawableReference, pybers.DrawableOther]


def formatZIndex(style: pybers.DrawableStyle) -> str:
    """Return a part's place in its order, `z-index 2`, or nothing where none is set."""
    return "" if style.zIndex is None else f"z-index {style.zIndex}"


def formatDrawableCounts(drawables: Sequence[pybers.DrawableOther]) -> list[str]:
    """Return a count of each type a sheet places, in the order the types list."""
    counts = Counter(each.drawableType for each in drawables)
    return [
        formatCountShown(counts[drawableType], label.lower(), plural)
        for drawableType, (label, plural) in drawableLabels.items()
    ]


__all__ = [
    "ReferencedDrawable", "drawableLabels", "formatDrawableCounts", "formatZIndex",
]
