# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""Where a cell is, how something points at it, and the column letter conversion.

Rectangles live in `pybers.addressing.ranges`, which imports this module and never the
other way around. The split is by what each has to represent: a single cell always
has a row and a column, and only a range has to express the absence of one.

Two things here return a valid-looking wrong answer rather than raising, which is
why each carries its own guard:

- **Column labels are base-26 with no zero digit.** Z is 26 and AA is 27, so an
  ordinary base conversion is off by one at every 26 boundary and selects a real
  column, simply not the requested one.
- **The dollar sign is a per-axis fact.** `$A1` locks the column and leaves the row
  free, and one formula holds an absolute column beside a relative row and then the
  reverse, so a single flag per reference cannot represent what Numbers stores.
"""

import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import overload, override

from pybers.addressing.text import (
    ReferenceError,
    atMarker,
    escapeSelectorName,
    formatQuotedReferenceText,
    formatReferenceText,
    readReferenceName,
    splitReferenceText,
)
from pybers.errors import composeRejection

# Rows and columns count from ONE throughout the model, because that is what
# Numbers shows and what a caller means by "row 1". Nothing here ever holds a stored
# coordinate.
firstRow: int = 1
firstColumn: int = 1

# The file counts rows and columns from zero, so an archive half subtracts this
# from a model coordinate and adds it to a stored one, and nowhere else converts.
originOffset: int = 1

# The far end of each axis, so a label nothing could have addressed is rejected
# instead of becoming a coordinate. `LEDGER` is a valid base-26 label and reads as
# column 144,936,576, which a formula then stored as an offset with nothing
# raising. The column figure is this repository's own, measured for the
# over-255-column work and stated in findings-01-values.md. The row figure is
# Apple's published one and is not measured here, so a document disproving it
# changes this line.
lastColumn: int = 1000
lastRow: int = 1000000

# Twenty-six letters with no zero digit, which is why neither conversion below is
# an ordinary base conversion.
alphabetSize: int = 26

absoluteMarker: str = "$"

cellPattern: re.Pattern[str] = re.compile(r"^(\$?)([A-Za-z]+)(\$?)([0-9]+)$")


def toColumnLetter(col: int) -> str:
    """Return the letter label for a column number, 1 to A and 27 to AA.

    The only public conversion in this direction, so a base-26 correction lands in
    one place rather than in each caller that grew its own. Bounded at both ends
    like `toColumnNumber`, so the two agree on which columns exist and stay inverses
    over every number either accepts.
    """
    if col < firstColumn:
        raise ReferenceError(composeRejection(
            f"Column {col}", "does not exist, since columns count from one, as "
            "Numbers shows them",
        ))
    if col > lastColumn:
        raise ReferenceError(composeRejection(
            f"Column {col}", f"is past column {lastColumn}, the last a Numbers table "
            "holds",
        ))
    letters = ""
    while col > 0:
        col, remainder = divmod(col - 1, alphabetSize)
        letters = chr(ord("A") + remainder) + letters
    return letters


def toColumnNumber(letters: str) -> int:
    """Return the column number for a letter label, A to 1 and AA to 27.

    Rejects a label past the last column a table can hold. Every letter is a valid
    base-26 digit, so `LEDGER` converts to 144,936,576 and reads as a column rather
    than as the word it is. A formula then stored that as an offset and nothing
    raised, which is the failure this whole library is built to avoid.
    """
    if not letters or not letters.isascii() or not letters.isalpha():
        raise ReferenceError(composeRejection(
            repr(letters), "is not a column label", "Write a column in letters, such "
            "as `B` or `AA`",
        ))
    col = 0
    for letter in letters.upper():
        col = col * alphabetSize + (ord(letter) - ord("A") + 1)
    if col > lastColumn:
        raise ReferenceError(composeRejection(
            repr(letters), f"is column {col}, past column {lastColumn}, the last a "
            "Numbers table holds",
        ))
    return col


def chooseMarker(absolute: bool) -> str:
    """Return the locking marker a coordinate is written with, or nothing."""
    return absoluteMarker if absolute else ""


@dataclass(frozen=True, slots=True, order=True)
class CellAddress:
    """Where a cell sits in any table, counted from one, with no table and no `$`.

    A lock describes how a reference moves when a formula is copied, never where a
    cell is, so an address has none and two spellings of one cell are one address.
    """

    row: int
    col: int

    def __post_init__(self) -> None:
        """Reject a coordinate outside a real table at construction rather than at use.

        The zero-based instinct then fails once, here, instead of in every method
        that takes an address. The far end is checked for the same reason and was
        not: `=Ledger` parsed to column 144,936,576 and raised nothing, because six
        letters are a valid base-26 label.
        """
        for axis, value in (("Row", self.row), ("Column", self.col)):
            if not isinstance(value, int) or isinstance(value, bool):
                raise ReferenceError(
                    composeRejection(f"{axis} {value!r}", "is not a whole number")
                )
        if self.row < firstRow:
            raise ReferenceError(composeRejection(
                f"Row {self.row}", "does not exist, since rows count from one, as "
                "Numbers shows them",
            ))
        if self.col < firstColumn:
            raise ReferenceError(composeRejection(
                f"Column {self.col}", "does not exist, since columns count from one, "
                "as Numbers shows them",
            ))
        if self.row > lastRow:
            raise ReferenceError(composeRejection(
                f"Row {self.row}", f"is past row {lastRow}, the last a Numbers table "
                "holds",
            ))
        if self.col > lastColumn:
            raise ReferenceError(composeRejection(
                f"Column {self.col}", f"is past column {lastColumn}, the last a "
                "Numbers table holds",
            ))

    @classmethod
    def parse(cls, text: str) -> CellAddress:
        """Return the address `B3` names, rejecting the `$` a reference alone holds."""
        reference = CellReference.parse(text)
        if reference.table is not None:
            raise ReferenceError(composeRejection(
                formatQuotedReferenceText(text), "selects a table, and an address is a "
                "position alone", f"Write it as {reference.address}, or parse a "
                "`CellReference` to keep the table",
            ))
        if reference.rowAbsolute or reference.colAbsolute:
            raise ReferenceError(composeRejection(
                formatQuotedReferenceText(text),
                "carries a `$` lock, and an address is a position alone",
                f"Write it as {reference.address}, or parse a `CellReference` to keep "
                "the lock",
            ))
        return reference.address

    def asRowColumn(self) -> tuple[int, int]:
        """Return this address as a (row, column) pair, both counted from one."""
        return (self.row, self.col)

    def __add__(self, offset: CellOffset) -> CellAddress:
        """Return the address `offset` away, rejected when it leaves every table."""
        if not isinstance(offset, CellOffset):
            return NotImplemented
        return CellAddress(self.row + offset.rows, self.col + offset.cols)

    @overload
    def __sub__(self, other: CellAddress) -> CellOffset: ...

    @overload
    def __sub__(self, other: CellOffset) -> CellAddress: ...

    def __sub__(self, other: CellAddress | CellOffset) -> CellOffset | CellAddress:
        """Return the distance to another address, or the address an offset back."""
        if isinstance(other, CellAddress):
            return CellOffset(self.row - other.row, self.col - other.col)
        if isinstance(other, CellOffset):
            return self + -other
        return NotImplemented

    @override
    def __str__(self) -> str:
        """Return the address as it is written, `B3`."""
        return f"{toColumnLetter(self.col)}{self.row}"


@dataclass(frozen=True, slots=True)
class CellOffset:
    """A signed distance between two addresses, in rows and columns, zero included.

    Kept apart from `CellAddress` because an address counts from one and is bounded,
    and a distance is neither, as a `timedelta` is kept apart from a `datetime`.
    """

    rows: int
    cols: int

    def __post_init__(self) -> None:
        for axis, value in (("Rows", self.rows), ("Columns", self.cols)):
            if not isinstance(value, int) or isinstance(value, bool):
                raise ReferenceError(
                    composeRejection(f"{axis} {value!r}", "is not a whole number")
                )

    def __add__(self, other: CellOffset) -> CellOffset:
        if not isinstance(other, CellOffset):
            return NotImplemented
        return CellOffset(self.rows + other.rows, self.cols + other.cols)

    def __sub__(self, other: CellOffset) -> CellOffset:
        if not isinstance(other, CellOffset):
            return NotImplemented
        return CellOffset(self.rows - other.rows, self.cols - other.cols)

    def __neg__(self) -> CellOffset:
        return CellOffset(-self.rows, -self.cols)


@dataclass(frozen=True, slots=True)
class SheetReference:
    """A sheet, by its name."""

    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ReferenceError(composeRejection(
                repr(self.name), "is not a sheet name, which is text of one character "
                "or more",
            ))

    @classmethod
    def parse(cls, text: str) -> SheetReference:
        """Return the sheet `Budget` or `Budget\\, draft` writes."""
        parts = splitReferenceText(text)
        if len(parts) != 1:
            raise ReferenceError(composeRejection(
                formatQuotedReferenceText(text), "selects more than a sheet",
                "Write a `::` inside a name as `\\:\\:`",
            ))
        return cls(readReferenceName(parts[0], text))

    @override
    def __str__(self) -> str:
        return escapeSelectorName(self.name)


class NamedStyleKind(StrEnum):
    """A kind of named style, as a selector's at-rule writes it."""

    PARAGRAPH = "paragraph-style"
    CHARACTER = "character-style"


@dataclass(frozen=True, slots=True)
class NamedStyleReference:
    """A named style, by its kind and its name, `@paragraph-style::Body`."""

    kind: NamedStyleKind
    name: str

    @classmethod
    def parse(cls, text: str) -> NamedStyleReference:
        """Return the style `@paragraph-style::Body` specifies, one exact name."""
        parts = splitReferenceText(text)
        kinds = [f"{atMarker}{each}" for each in NamedStyleKind]
        if len(parts) != 2 or parts[0].strip() not in kinds:
            raise ReferenceError(composeRejection(
                formatQuotedReferenceText(text), "specifies no named style",
                "Write one as '@paragraph-style::Body' or '@character-style::Italic'",
            ))
        kind = NamedStyleKind(parts[0].strip().removeprefix(atMarker))
        return cls(kind, readReferenceName(parts[1], text))

    @override
    def __str__(self) -> str:
        return formatReferenceText(
            f"{atMarker}{self.kind}", escapeSelectorName(self.name)
        )


@dataclass(frozen=True, slots=True)
class DrawableReference:
    """A drawable, by its sheet and each level's type and place among that type.

    `Sheet 1::@group:nth-of-type(1)::@shape:nth-of-type(2)` is the second shape from
    the back in the sheet's first group, each place counted from one.
    """

    sheetName: str
    levels: tuple[tuple[str, int], ...]

    @override
    def __str__(self) -> str:
        return formatReferenceText(
            escapeSelectorName(self.sheetName),
            *(f"{atMarker}{drawableType}:nth-of-type({place})"
              for drawableType, place in self.levels),
        )


@dataclass(frozen=True, slots=True)
class FontReference:
    """A font a document's styles state, by PostScript name, `@font::Avenir-Book`."""

    postScriptName: str

    @override
    def __str__(self) -> str:
        return formatReferenceText(
            f"{atMarker}font", escapeSelectorName(self.postScriptName)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class TableReference:
    """A table, by its name, and by its sheet's when another sheet shares the name."""

    sheet: SheetReference | None = None
    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ReferenceError(composeRejection(
                repr(self.name), "is not a table name, which is text of one character "
                "or more",
            ))

    @classmethod
    def parse(cls, text: str) -> TableReference:
        """Return the table `Q3` or `Budget::Q3` writes, qualified as far as written."""
        parts = splitReferenceText(text)
        if len(parts) > 2:
            raise ReferenceError(composeRejection(
                formatQuotedReferenceText(text),
                "selects more than a sheet and a table",
                "Write a `::` inside a name as `\\:\\:`",
            ))
        return buildTableReference(parts, text)

    @override
    def __str__(self) -> str:
        name = escapeSelectorName(self.name)
        if self.sheet is None:
            return name
        return formatReferenceText(str(self.sheet), name)


def buildTableReference(parts: list[str], text: str) -> TableReference:
    """Return the table one or two written parts name, the sheet's first."""
    sheet = None if len(parts) < 2 else SheetReference(
        readReferenceName(parts[0], text)
    )
    return TableReference(sheet=sheet, name=readReferenceName(parts[-1], text))


def splitTableName(text: str) -> tuple[TableReference | None, str]:
    """Return the table written before an address, if any, and the address."""
    parts = splitReferenceText(text.strip())
    if len(parts) > 3:
        raise ReferenceError(composeRejection(
            formatQuotedReferenceText(text),
            "selects more than a sheet, a table and a cell",
            "Write a `::` inside a name as `\\:\\:`",
        ))
    table = buildTableReference(parts[:-1], text) if len(parts) > 1 else None
    return table, parts[-1]


@dataclass(frozen=True, slots=True)
class CellReference:
    """How something points at a cell: its address, a lock per axis, and a table.

    The table is named only when the context needs it, as a path is relative or
    absolute. Frozen because a reference is a value: two callers specifying B2 hold the
    same reference, and neither may change what the other points at.
    """

    row: int
    col: int
    rowAbsolute: bool = field(default=False, kw_only=True)
    colAbsolute: bool = field(default=False, kw_only=True)
    table: TableReference | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        """Check the position by building the address it stands on."""
        CellAddress(self.row, self.col)

    @property
    def address(self) -> CellAddress:
        """Return where this reference points, with its locks and table set aside."""
        return CellAddress(self.row, self.col)

    @property
    def sheet(self) -> SheetReference | None:
        """Return the sheet this reference names, or None when it names none."""
        return None if self.table is None else self.table.sheet

    @classmethod
    def parse(cls, reference: str) -> CellReference:
        """Return the reference `B3`, `Q3::B$3` or `Budget::Q3::$B$3` writes.

        `$A1` and `A1` name the same cell and compare unequal, because locking is
        part of what was written and has to survive being read back out. A table is
        named as far as the text names it, and no further.
        """
        table, cellText = splitTableName(reference)
        match = cellPattern.match(cellText.strip())
        if match is None:
            raise ReferenceError(composeRejection(
                formatQuotedReferenceText(reference), "is not a cell reference",
                "Write it as `B3`, `Q3::B3` or `Budget::Q3::B3`",
            ))
        colMarker, letters, rowMarker, digits = match.groups()
        # Checked against the written form rather than left to the constructor,
        # which would report row 0 without saying that `A0` is where it came from.
        if int(digits) < firstRow:
            raise ReferenceError(composeRejection(
                formatQuotedReferenceText(reference),
                f"selects row {int(digits)}, which does not exist, since rows count "
                "from one",
            ))
        return cls(
            int(digits),
            toColumnNumber(letters),
            rowAbsolute=rowMarker == absoluteMarker,
            colAbsolute=colMarker == absoluteMarker,
            table=table,
        )

    def asReference(self) -> str:
        """Return this address as it would be written, markers included."""
        return (
            f"{chooseMarker(self.colAbsolute)}{toColumnLetter(self.col)}"
            f"{chooseMarker(self.rowAbsolute)}{self.row}"
        )

    def asRowColumn(self) -> tuple[int, int]:
        """Return the position as a (row, column) pair, both counted from one."""
        return (self.row, self.col)

    @override
    def __str__(self) -> str:
        """Return the written form, qualified by its table when it names one."""
        if self.table is None:
            return self.asReference()
        return formatReferenceText(str(self.table), self.asReference())


# What a caller may hand to anything that addresses one cell. The string form is
# included deliberately: `table.cell("A1")` is how this library is meant to read at
# a call site, and the string is parsed at the boundary rather than carried around.
CellReferenceLike = CellReference | CellAddress | str


@dataclass(frozen=True, slots=True)
class TextSliceReference:
    """A slice of one cell's or drawable's text, written `Q3::B4:slice(6:13)`.

    Positions count Python characters. Both `:text()` and `:slice()` produce one, and
    it always prints in the `:slice()` form so it pastes back as a selector.
    """

    part: CellReference | DrawableReference
    start: int
    end: int

    @property
    def textSlice(self) -> slice:
        """Return this part as a Python `slice` of the cell's text."""
        return slice(self.start, self.end)

    @override
    def __str__(self) -> str:
        # Imported here because the rich text feature itself imports addressing.
        from pybers.richtext.slices import formatTextSlice, sliceMarker

        return f"{self.part}:{sliceMarker}({formatTextSlice(self.textSlice)})"


def toCellReference(address: CellReferenceLike) -> CellReference:
    """Return a `CellReference` for whichever of its forms was given."""
    if isinstance(address, str):
        return CellReference.parse(address)
    if isinstance(address, CellAddress):
        return CellReference(address.row, address.col)
    return address


def toCellReferenceNamed(
    address: CellReferenceLike | None, row: int | None, col: int | None
) -> CellReference:
    """Return the cell an address names, or the one `row=` and `col=` name together.

    Rejects both forms at once and a lone axis. A `bool` is rejected as a coordinate
    because Python counts `True` as 1, which no caller writing `row=True` meant.
    """
    if address is not None:
        if row is not None or col is not None:
            raise ReferenceError(composeRejection(
                f"{address} with row and col", "specifies one cell twice",
                "Give the address, or row and col",
            ))
        return toCellReference(address)
    if (
        isinstance(row, int)
        and isinstance(col, int)
        and not isinstance(row, bool)
        and not isinstance(col, bool)
    ):
        return CellReference(row, col)
    raise ReferenceError(composeRejection(
        f"row={row!r}, col={col!r}", "specifies no cell, which needs both as "
        "whole numbers", "Give both, or an address such as 'E3'",
    ))
