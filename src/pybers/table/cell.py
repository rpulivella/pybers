# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""One cell: where it sits, what it holds, and how it is pointed at from anywhere.

A cell's value is a `CellValue`, never a `float`, because Numbers stores numbers as
decimal128. A cell knows the table holding it, so reading or writing its formula as
text, and pointing at it from anywhere, needs nothing passed in.
"""

import datetime
from dataclasses import dataclass, field, fields, replace
from decimal import Context, Decimal
from typing import TYPE_CHECKING, NoReturn, override

from pybers.absence import UNCHANGED, UNDETERMINED
from pybers.addressing.ranges import CellRange
from pybers.addressing.reference import CellAddress, CellReference
from pybers.currency import CurrencyAmount, CurrencyError, findCurrency
from pybers.errors import WriteError, composeRejection, nothingWritten
from pybers.format.controls import CellControl
from pybers.format.formats import (
    CellFormat,
    CellFormatAutomatic,
    CellFormatCheckbox,
    CellFormatCurrency,
    CellFormatStarRating,
    CellFormatText,
    findFormatShown,
)
from pybers.formula.formatting import formatFormula
from pybers.formula.nodes import Formula, FormulaTextError
from pybers.formula.parse import parseFormula
from pybers.richtext.tree import RichText
from pybers.style.cells import CellStyle, findOverrides
from pybers.style.typography import ParagraphStyle, ParagraphStyleApplied
from pybers.table.borders import CellBorders
from pybers.table.changes import CellChange
from pybers.table.kinds import (
    CellKind,
    CellPresentation,
    CellStorage,
    emptyStorage,
    findCellKind,
    isSameValue,
)
from pybers.table.merges import MergeRange
from pybers.timezone import machineTimeZone, toWallClockTime

if TYPE_CHECKING:
    # Guarded because `cells` imports this module, and the link back is a type
    # reference rather than anything this module calls.
    from pybers.table.cells import Table


# IEEE-754 decimal128, which is exactly what Numbers stores a numeric cell as: 34
# significant digits with this exponent range. Declared here so that any arithmetic a
# caller performs through this library rounds the way Numbers itself rounds, rather
# than the way Python's 28-digit default happens to.
decimal128Context: Context = Context(prec=34, Emax=6144, Emin=-6143)

# What a cell may hold. Deliberately not `float` anywhere.
#
# Decimal is not a compromise here, it is the matching type. Verified 2026-08-17:
# Decimal("0.1") + Decimal("0.2") == Decimal("0.3") is True, and 1.1 * 1.1 is exactly
# 1.21, where float64 gets both wrong. Division still rounds (1/3 * 3 is 0.999...9)
# but that is inherent to decimal arithmetic and Numbers, using the same decimal128,
# behaves identically. Matching its rounding is the point.
#
# Scaled integers, the fixed-point trick from finance software, were considered and
# rejected: that works because money has a fixed scale, whereas a spreadsheet cell
# ranges from 1e-300 to 1e300. It would also mean converting between two number systems
# on every read and write, which reintroduces exactly the error being avoided.
#
# THE FAILURE THIS PREVENTS, and the reason to build values from strings:
# Decimal(0.1) carries the float's binary error straight in, yielding
# 0.1000000000000000055511151231257827...
# Decimal("0.1") does not. Never construct a cell value from a float.
CellValue = (
    Decimal
    | CurrencyAmount
    | str
    | bool
    | datetime.datetime
    | datetime.timedelta
    | None
)


@dataclass(frozen=True, slots=True)
class CellCopy:
    """The cell whose stored record a save duplicates."""

    source: Cell


def toCellValue(
    value: object, address: CellAddress, zone: datetime.tzinfo = machineTimeZone
) -> CellValue:
    """Return a value as a cell holds it: an `int` exact, a date as wall-clock time.

    A `date` is midnight and an aware `datetime` is converted to `zone`, since a
    cell stores wall-clock time alone. A `float` is rejected.
    """
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        raise WriteError(composeRejection(
            f"The float {value!r} given for {address}", "carries binary rounding "
            "error", f"Give Decimal({str(value)!r}) instead", nothingWritten,
        ))
    if isinstance(value, datetime.datetime):
        return toWallClockTime(value, zone)
    if isinstance(value, datetime.date):
        return datetime.datetime.combine(value, datetime.time())
    if isinstance(value, Decimal):
        # Local, so importing the model never loads the persistence layer.
        from pybers._persistence.decimal128 import Decimal128, Decimal128Error

        try:
            Decimal128(value)
        except Decimal128Error as exc:
            raise WriteError(composeRejection(
                str(address), f"cannot hold {value}, since Numbers stores a finite "
                "number of at most 34 significant digits", notDone=nothingWritten,
            )) from exc
        return value
    if isinstance(value, CurrencyAmount):
        try:
            findCurrency(value.currency)
        except CurrencyError as exc:
            raise WriteError(composeRejection(
                str(address), f"cannot hold {value}, since {value.currency!r} is not "
                "a currency Numbers offers", notDone=nothingWritten,
            )) from exc
        toCellValue(value.amount, address, zone)
        return value
    if isinstance(value, str | datetime.timedelta):
        return value
    raise WriteError(composeRejection(
        str(address), f"cannot hold a {type(value).__name__}", "Give a Decimal, a "
        "CurrencyAmount, an int, a str, a bool, a datetime, a date, a timedelta or "
        "None", nothingWritten,
    ))



def findWrittenValue(
    value: object, address: CellAddress, zone: datetime.tzinfo, current: CellValue
) -> CellValue:
    """Return the value a write leaves in a cell holding `current`.

    A number typed into a currency cell keeps its currency, as Numbers does.
    """
    written = toCellValue(value, address, zone)
    if isinstance(written, Decimal) and isinstance(current, CurrencyAmount):
        return CurrencyAmount(written, current.currency)
    return written


def raiseValueOverFormula(where: CellReference | CellAddress) -> NoReturn:
    """Reject a value written over a cell a formula backs, which would discard it."""
    raise WriteError(composeRejection(
        str(where), "holds a formula. A value written there would discard it",
        "Replace the formula, or clear it first", nothingWritten,
    ))


@dataclass(slots=True)
class Cell:
    """One cell's value and optional formula, at an address.

    `value` is the result Numbers last cached, never derived from `formula`, so the
    two disagree until it recalculates. `kind` and `presentation` say what the
    record stores and how it shows it.
    """

    address: CellAddress
    _value: CellValue = field(default=None, kw_only=True)
    formula: Formula | None = None
    # The record as read, copied or saved.
    _stored: CellStorage = field(default=emptyStorage, repr=False, kw_only=True)
    # The format an edit asked the next save to write, None when none did.
    _formatAsked: CellFormat | None = field(
        default=None, repr=False, compare=False, kw_only=True
    )
    # The control an edit asked the next save to give, None to remove the one it has.
    _controlAsked: CellControl | None | UNCHANGED = field(
        default=UNCHANGED, repr=False, compare=False, kw_only=True
    )
    # The cell style an edit asked the next save to write, None to remove the box's.
    _cellStyleAsked: CellStyle | None | UNCHANGED = field(
        default=UNCHANGED, repr=False, compare=False, kw_only=True
    )
    # The paragraph style an edit asked the next save to write, None to remove it.
    _paragraphStyleAsked: ParagraphStyleApplied | None | UNCHANGED = field(
        default=UNCHANGED, repr=False, compare=False, kw_only=True
    )
    # The rich text an edit asked the next save to write, None to make it plain.
    _richTextAsked: RichText | None | UNCHANGED = field(
        default=UNCHANGED, repr=False, compare=False, kw_only=True
    )
    # The value that record holds, so an edit since is told from it.
    _storedValue: CellValue = field(
        default=None, repr=False, compare=False, kw_only=True
    )
    # Where the file stores this cell's record, so a save can tell that it moved.
    _origin: CellAddress | None = field(
        default=None, repr=False, compare=False, kw_only=True
    )
    # The conditions of its highlighting rules, one per rule, hosted here.
    _conditions: tuple[Formula, ...] = field(
        default=(), repr=False, compare=False, kw_only=True
    )
    # The cell whose stored record a save duplicates here, set by a fill or a copy.
    _copiedFrom: CellCopy | None = field(
        default=None, repr=False, compare=False, kw_only=True
    )
    # The table this belongs to, so that reading or writing a formula as text needs
    # neither the cell's own address nor the names of the other tables passed in.
    # Excluded from equality and `repr` for the reason `Document._package` is: it is
    # where this cell sits rather than what it holds.
    table: Table | None = field(
        default=None, repr=False, compare=False, kw_only=True
    )

    @property
    def formulaText(self) -> str | UNDETERMINED | None:
        """This cell's formula as Numbers displays it, or None when it holds none.

        `UNDETERMINED` for one that has no text, such as a pivot table's total.
        Assigning text parses it here. `formulaSet` also takes an address by name.
        """
        if self.formula is None:
            return None
        try:
            return formatFormula(
                self.formula, self.address, tables=self.tableNames,
                sizes=self._tableSizes,
            )
        except FormulaTextError:
            return UNDETERMINED

    @formulaText.setter
    def formulaText(self, text: str) -> None:
        """Give this cell the formula a written expression describes."""
        self.formulaSet(text)

    def formulaSet(
        self, text: str, **pieces: CellRange | CellReference
    ) -> Formula:
        """Give this cell the formula text describes, and return what was stored.

        A keyword argument fills a `{name}` in the text with an address this library
        already validated, so `formulaSet("=SUM({sales})", sales=extent)` never
        splices one into a string and parses it back out.
        """
        self.formula = parseFormula(
            text, self.address, tables=self.tableNames, pieces=pieces
        )
        return self.formula

    @override
    def __repr__(self) -> str:
        """Return the fields the dataclass shows, a private one under its public name.

        Built from the field list rather than written out, so a field added later
        shows without anyone remembering to add it here.
        """
        shown = (
            (each.name.removeprefix("_"), getattr(self, each.name.removeprefix("_")))
            for each in fields(self)
            if each.repr
        )
        return f"Cell({', '.join(f'{name}={value!r}' for name, value in shown)})"

    @property
    def reference(self) -> CellReference:
        """Return how to point at this cell from anywhere: its address, table and sheet.

        Built from the owners on every call, so renaming the table or the sheet, or an
        edit that moves the cell, never leaves a stale copy behind.
        """
        table = None if self.table is None else self.table.reference
        return CellReference(self.address.row, self.address.col, table=table)

    @property
    def value(self) -> CellValue:
        """Return the value this cell holds, as Numbers last cached it for a formula."""
        return self._value

    @value.setter
    def value(self, value: CellValue | int | datetime.date) -> None:
        """Set this cell's value whatever it held, rejecting a `float`."""
        self._valueSet(value)

    @property
    def valueCached(self) -> bool:
        """Report whether `value` is the one Numbers last cached for a formula."""
        return self.formula is not None

    @property
    def timeZone(self) -> datetime.tzinfo:
        """Return the zone an aware `datetime` written here is converted to."""
        document = None if self.table is None else self.table.document
        return machineTimeZone if document is None else document.timeZone

    def _valueSet(self, value: object) -> CellChange:
        """Set this cell's value and return the change.

        A value of another kind takes that kind's Automatic format when saved, so
        a format chosen for the old kind goes with it, as it does with a control that
        cannot show the value. A currency amount's format is always a chosen one.
        """
        written = findWrittenValue(value, self.address, self.timeZone, self._value)
        if self.formula is not None:
            raiseValueOverFormula(self.reference)
        valueBefore, before = self._value, self.kind
        shownBefore = self.presentation
        formatBefore, controlBefore = shownBefore.format, shownBefore.control
        after = findCellKind(written, self._stored.kind, self._storedValue, False)
        if not (after is before and isSameValue(valueBefore, written)):
            self._value = written
            self._richTextAsked = UNCHANGED
            control = self._stored.presentation.control
            dropped = control is not None and not self._isControlKept()
            if after is not before or dropped:
                self._formatAsked = (
                    CellFormatCurrency() if isinstance(written, CurrencyAmount)
                    else CellFormatAutomatic()
                )
        return CellChange(
            self.reference, valueBefore, written, before, after, formatBefore,
            self.presentation.format, controlBefore, self.presentation.control,
        )

    def _formatRequest(self, cellFormat: CellFormat) -> None:
        """Ask the next save to write a format here, unless the cell shows it now."""
        shown = self.presentation.format
        automatic = isinstance(cellFormat, CellFormatAutomatic)
        if cellFormat != shown and not (
            automatic and isinstance(shown, CellFormatAutomatic)
        ):
            self._formatAsked = cellFormat

    def _isControlKept(self) -> bool:
        """Report whether a save keeps the stored control, which shows the value."""
        control = self._stored.presentation.control
        if control is None:
            return False
        if isSameValue(self.value, self._storedValue):
            return True
        return self.kind is self._stored.kind and control.showsValue(self.value)

    def _controlRequest(self, control: CellControl | None) -> None:
        """Ask the next save to give this cell a control, or none, unless it has it."""
        shown = self.presentation
        if control == shown.control:
            return
        self._controlAsked = control
        family = None if shown.format is None else findFormatShown(shown.format)
        # A checkbox or a star rating is a format too, so removing one leaves Automatic.
        if control is None and self._formatAsked is None and family in (
            CellFormatCheckbox(), CellFormatStarRating()
        ):
            self._formatAsked = CellFormatAutomatic()

    def _isStorageNeeded(self) -> bool:
        """Report whether a save must store a record for this cell, for a style too."""
        return (
            self.formula is not None or self.value is not None
            or self._formatAsked is not None
            or any(
                asked is not None and asked is not UNCHANGED
                for asked in (self._cellStyleAsked, self._paragraphStyleAsked)
            )
        )

    def _isFormatChosen(self) -> bool:
        """Report whether a person chose the format this cell's save writes.

        A chosen format a save must choose afresh is UNDETERMINED to a caller, and
        its record still says it was chosen.
        """
        shown = self.presentation.format
        if shown is UNDETERMINED:
            shown = self._stored.presentation.format
        return shown is not None and shown is not UNDETERMINED and not isinstance(
            shown, CellFormatAutomatic
        )

    @property
    def kind(self) -> CellKind:
        """Return the kind of value this cell stores, following `value` once edited."""
        pending = (
            self.formula is not None and self._origin is None
            and self._copiedFrom is None
        )
        if self._richTextAsked is not UNCHANGED and isinstance(self.value, str):
            return CellKind.TEXT if self._richTextAsked is None else CellKind.RICH_TEXT
        return findCellKind(self.value, self._stored.kind, self._storedValue, pending)

    @property
    def presentation(self) -> CellPresentation:
        """Return how this cell shows its value: its format and its control."""
        presentation = self._stored.presentation
        # A save choosing afresh leaves Automatic Automatic, with only its pick open.
        pending = (
            CellFormatAutomatic()
            if isinstance(presentation.format, CellFormatAutomatic) else UNDETERMINED
        )
        if presentation.control is not None and not self._isControlKept():
            presentation = replace(presentation, control=None, format=pending)
        if self.kind is not self._stored.kind:
            presentation = replace(presentation, format=pending)
        if self._formatAsked is not None:
            presentation = replace(presentation, format=self._formatAsked)
        if self._controlAsked is not UNCHANGED:
            presentation = replace(presentation, control=self._controlAsked)
        # None of the 897 formula records in the documents keeps a chosen Text format.
        if self.formula is not None and presentation.format == CellFormatText():
            presentation = replace(
                presentation, format=CellFormatAutomatic(CellFormatText())
            )
        return presentation

    @property
    def cellStyle(self) -> CellStyle | None:
        """Return what this cell's own style states about its box, or None."""
        if self._cellStyleAsked is not UNCHANGED:
            return self._cellStyleAsked
        return self._stored.cellStyle

    def _cellStyleRequest(self, cellStyle: CellStyle | None) -> None:
        """Ask the next save to give this cell a box style, unless it shows it now.

        What equals the inherited value is dropped first, so setting a default
        writes nothing.
        """
        inherited = CellStyle() if self.table is None else (
            self.table._cellStyleInheritedFind(self.address)
        )
        wanted = findOverrides(cellStyle, inherited)
        if wanted != findOverrides(self.cellStyle, inherited):
            self._cellStyleAsked = wanted

    @property
    def paragraphStyle(self) -> ParagraphStyleApplied | None:
        """Return the named paragraph style this cell follows and its variation.

        None where the cell follows its section's style, as Numbers stores a cell
        whose alignment is left to Automatic, and None for rich text, whose
        paragraphs hold their own styles in `richText`.
        """
        if self.richText is not None:
            return None
        if self._paragraphStyleAsked is not UNCHANGED:
            return self._paragraphStyleAsked
        return self._stored.paragraphStyle

    def paragraphStyleComputed(self) -> ParagraphStyle | None:
        """Return every property this cell's text shows, its section's style included.

        None outside a document, and None for rich text, whose paragraphs hold their
        own styles in `richText`.
        """
        table = self.table
        if table is None or table.document is None or self.richText is not None:
            return None
        return table.cellParagraphStyleComputed(self.address)

    def paragraphStyleInheritedFind(self) -> ParagraphStyleApplied | None:
        """Return the section's paragraph style this cell follows, stating none itself.

        None where the cell states its own, holds rich text, or sits in no table.
        """
        table = self.table
        if self.paragraphStyle is not None or self.richText is not None or (
            table is None
        ):
            return None
        return table.cellParagraphStyleInheritedFind(self.address)

    def paragraphStylesFind(self) -> tuple[ParagraphStyleApplied, ...]:
        """Return every paragraph style this cell's text follows.

        A rich cell follows each paragraph's style, and a plain cell its own or else its
        section's.
        """
        if self.richText is not None:
            return tuple(each.paragraphStyle for each in self.richText.paragraphs)
        followed = self.paragraphStyle or self.paragraphStyleInheritedFind()
        return () if followed is None else (followed,)

    def _paragraphStyleRequest(self, applied: ParagraphStyleApplied | None) -> None:
        """Ask the next save to give this cell a paragraph style, unless it has it."""
        if applied != self.paragraphStyle:
            self._paragraphStyleAsked = applied

    @property
    def richText(self) -> RichText | None:
        """Return this cell's paragraphs and spans, or None where its text is plain.

        A rich cell's paragraph styles live here alone, so its `paragraphStyle` is None.
        """
        if self._richTextAsked is not UNCHANGED:
            return self._richTextAsked
        return self._stored.richText if self.kind is CellKind.RICH_TEXT else None

    def _richTextRequest(
        self, richText: RichText | None, paragraphStyle: ParagraphStyleApplied | None
    ) -> None:
        """Ask the next save for rich text, or for plain text in a paragraph style.

        Plain text keeps the paragraph style its paragraphs shared, since a plain
        cell's record holds it (findings-04-text.md, `117b` C).
        """
        if richText == self.richText and (
            richText is not None or paragraphStyle == self.paragraphStyle
        ):
            return
        self._richTextAsked = richText
        if richText is None:
            self._paragraphStyleAsked = paragraphStyle

    @property
    def borders(self) -> CellBorders:
        """Return this cell's four sides, each the stroke it and its neighbor store.

        A merged cell's sides run along the whole merge.
        """
        if self.table is None:
            return CellBorders()
        return self.table._bordersRead(self.address)

    @property
    def unrecognizedTypeCode(self) -> int | None:
        """Return the record type pybers does not know, when the kind is UNKNOWN."""
        unknown = self.kind is CellKind.UNKNOWN
        return self._stored.unrecognizedTypeCode if unknown else None

    def textLiteralSet(self, text: str) -> None:
        """Hold text Numbers will not interpret, as a cell formatted Text before typing.

        `=SUM(A1:A5)` then stays that text when somebody edits the cell. Rejected on a
        cell holding a formula, which this would discard.
        """
        if not isinstance(text, str):
            raise WriteError(composeRejection(
                f"The literal text {text!r}", "is not a str", None, nothingWritten
            ))
        if self.formula is not None:
            raiseValueOverFormula(self.reference)
        self._value = text
        self._formatRequest(CellFormatText())

    @property
    def tableNames(self) -> frozendict[str, str]:
        """Return the names a formula in this cell knows its document's tables by.

        Computed from the sheet each time rather than cached, because a table
        renamed after a cached copy was taken would write a formula pointing at
        whichever table now answers to the old name.
        """
        sheet = None if self.table is None else self.table.sheet
        return frozendict() if sheet is None else sheet.tableIdentities

    @property
    def _tableSizes(self) -> dict[str | None, tuple[int, int]]:
        """Return each table's rows and columns by identity, this cell's under None."""
        if self.table is None:
            return {}
        sizes: dict[str | None, tuple[int, int]] = {
            None: (self.table.rowCount, self.table.colCount)
        }
        document = self.table.document
        if document is not None:
            sizes |= {table.identifier: (table.rowCount, table.colCount)
                      for sheet in document.sheets for table in sheet.tables
                      if table.identifier}
        return sizes

    @property
    def mergeAnchored(self) -> MergeRange | None:
        """Return the merge this cell anchors, or None when it anchors none."""
        if self.table is None:
            return None
        merge = self.table.mergeFind(self.address)
        if merge is None or merge.anchor != self.address:
            return None
        return merge


__all__ = [
    "Cell", "CellCopy", "CellValue",
    "decimal128Context",
    "findWrittenValue",
    "raiseValueOverFormula", "toCellValue",
]
