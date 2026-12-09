# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""What a write did to each cell: every part before and after, and what it skipped."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pybers.absence import UNDETERMINED
from pybers.addressing.reference import CellReference
from pybers.format.controls import CellControl
from pybers.format.formats import CellFormat
from pybers.richtext.runs import RichText
from pybers.status import PartSkip
from pybers.style.cells import CellStyle
from pybers.style.typography import ParagraphStyleApplied
from pybers.table.borders import CellBorders
from pybers.table.kinds import CellKind, isSameValue

if TYPE_CHECKING:
    from pybers.table.cell import CellValue


@dataclass(frozen=True, slots=True)
class CellChange:
    """What a write did to one cell, and how far its table grew."""

    reference: CellReference
    valueBefore: CellValue
    valueAfter: CellValue
    kindBefore: CellKind
    kindAfter: CellKind
    formatBefore: CellFormat | UNDETERMINED | None
    formatAfter: CellFormat | UNDETERMINED | None
    controlBefore: CellControl | None
    controlAfter: CellControl | None
    cellStyleBefore: CellStyle | None = None
    cellStyleAfter: CellStyle | None = None
    paragraphStyleBefore: ParagraphStyleApplied | None = None
    paragraphStyleAfter: ParagraphStyleApplied | None = None
    richTextBefore: RichText | None = None
    richTextAfter: RichText | None = None
    bordersBefore: CellBorders = CellBorders()
    bordersAfter: CellBorders = CellBorders()
    rowsAdded: int = 0
    colsAdded: int = 0

    @property
    def changed(self) -> bool:
        """Report whether anything differs, a grown table included."""
        return bool(
            self.rowsAdded or self.colsAdded
            or self.kindBefore is not self.kindAfter
            or self.formatBefore != self.formatAfter
            or self.controlBefore != self.controlAfter
            or self.cellStyleBefore != self.cellStyleAfter
            or self.paragraphStyleBefore != self.paragraphStyleAfter
            or self.richTextBefore != self.richTextAfter
            or self.bordersBefore != self.bordersAfter
            or not isSameValue(self.valueBefore, self.valueAfter)
        )


@dataclass(frozen=True, slots=True)
class CellChanges:
    """What a write did to each cell a selector matched, and each part it skipped."""

    changes: tuple[CellChange, ...]
    skipped: tuple[PartSkip, ...] = ()

    @property
    def changed(self) -> bool:
        """Report whether any cell changed."""
        return any(each.changed for each in self.changes)

    def __add__(self, other: CellChanges) -> CellChanges:
        """Return two writes' changes and skips as one, in the order they were made."""
        return CellChanges(
            self.changes + other.changes, self.skipped + other.skipped
        )


__all__ = ["CellChange", "CellChanges"]
