# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
How `pybers show` prints a sheet's drawables other than its tables.

Each prints as a part: its type's label, its reference and its `z-index`, then its
drawable style, and a group its members beneath it (docs/cli-design.md).
"""

from collections import Counter
from collections.abc import Sequence

from rich.console import Group, RenderableType

import pybers
from pybers.cli._report import (
    childIndent,
    formatCountShown,
    formatFields,
    formatSegments,
    listChildren,
)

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


def formatDrawable(
    entry: ReferencedDrawable, entries: Sequence[ReferencedDrawable], indent: int
) -> Group:
    """Return one drawable as a part, a group with its members beneath it."""
    reference, drawable = entry
    label, _ = drawableLabels[drawable.drawableType]
    depth = len(reference.levels)
    members = [
        each for each in entries
        if len(each[0].levels) == depth + 1
        and each[0].levels[:depth] == reference.levels
    ]
    inner = indent + childIndent
    return Group(
        formatSegments(
            indent, label, str(reference), formatZIndex(drawable.drawableStyle),
            formatCountShown(len(members), "member"),
            (f"archive type {drawable.archiveType}"
             if isinstance(drawable, pybers.DrawableUnknown) else ""),
        ),
        formatFields(
            inner,
            ("Drawable style", pybers.formatDrawableStyle(drawable.drawableStyle)),
        ),
        *listChildren([formatDrawable(each, entries, inner) for each in members]),
    )


def formatDrawableCounts(drawables: Sequence[pybers.DrawableOther]) -> list[str]:
    """Return a count of each type a sheet places, in the order the types list."""
    counts = Counter(each.drawableType for each in drawables)
    return [
        formatCountShown(counts[drawableType], label.lower(), plural)
        for drawableType, (label, plural) in drawableLabels.items()
    ]


def listSheetParts(sheet: pybers.Sheet) -> list[tuple[int, RenderableType]]:
    """Return each top-level drawable but a table, with its place in the order."""
    entries = list(sheet.drawablesIterate())
    return [
        (each[1].drawableStyle.zIndex or 0, formatDrawable(each, entries, childIndent))
        for each in entries if len(each[0].levels) == 1
    ]


__all__ = ["formatDrawable", "formatDrawableCounts", "formatZIndex", "listSheetParts"]
