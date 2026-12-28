# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""The changes an edit makes to drawables, and the parts it skips."""

from dataclasses import dataclass

from pybers.addressing.reference import DrawableReference, TableReference
from pybers.drawable.drawables import DrawableStyle
from pybers.richtext.tree import RichText
from pybers.status import PartSkip


@dataclass(frozen=True, slots=True)
class DrawableChange:
    """An edit's change to any drawable, including tables, and its text if present.

    `drawableStyleAfter` is None for a drawable the edit removed.
    """

    reference: DrawableReference | TableReference
    drawableStyleBefore: DrawableStyle
    drawableStyleAfter: DrawableStyle | None
    richTextBefore: RichText | None = None
    richTextAfter: RichText | None = None

    @property
    def changed(self) -> bool:
        """Report whether the style or the text differs."""
        return (
            self.drawableStyleBefore != self.drawableStyleAfter
            or self.richTextBefore != self.richTextAfter
        )


@dataclass(frozen=True, slots=True)
class DrawableChanges:
    """An edit's changes to every matching drawable, and the parts it skipped."""

    changes: tuple[DrawableChange, ...]
    skipped: tuple[PartSkip, ...] = ()

    @property
    def changed(self) -> bool:
        """Report whether any drawable changed."""
        return any(each.changed for each in self.changes)

    def __add__(self, other: DrawableChanges) -> DrawableChanges:
        """Combine the changes and skips of two edits, in order."""
        return DrawableChanges(
            self.changes + other.changes, self.skipped + other.skipped
        )


__all__ = ["DrawableChange", "DrawableChanges"]
