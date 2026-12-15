# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A drawable style update's changes: each style before and after, and each skip."""

from dataclasses import dataclass

from pybers.addressing.reference import DrawableReference, TableReference
from pybers.drawable.drawables import DrawableStyle
from pybers.status import PartSkip


@dataclass(frozen=True, slots=True)
class DrawableChange:
    """An update's change to one drawable's style, a table's included."""

    reference: DrawableReference | TableReference
    drawableStyleBefore: DrawableStyle
    drawableStyleAfter: DrawableStyle

    @property
    def changed(self) -> bool:
        """Report whether the style differs."""
        return self.drawableStyleBefore != self.drawableStyleAfter


@dataclass(frozen=True, slots=True)
class DrawableChanges:
    """An update's changes to each matched drawable, and each part skipped."""

    changes: tuple[DrawableChange, ...]
    skipped: tuple[PartSkip, ...] = ()

    @property
    def changed(self) -> bool:
        """Report whether any drawable changed."""
        return any(each.changed for each in self.changes)


__all__ = ["DrawableChange", "DrawableChanges"]
