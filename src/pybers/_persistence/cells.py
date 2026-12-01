#!/usr/bin/env python3
"""\
Cell values: the one part of the format the protobuf schemas do not describe.

A table's rows live in `TST.Tile`, but the cells inside a row do not. They sit in an
opaque `cell_storage_buffer` indexed by a `cell_offsets` array, in a layout Apple
never published. Everything here was reverse-engineered against the documents under
tests/fixtures/ and tests/measurements/, each of which carries a row of text labels
describing its own contents, which is what makes a decode verifiable rather than
merely plausible.

The failure mode to keep in mind while reading this module: a wrong offset in this
format yields **wrong numbers, not an exception**. Every field is a fixed-width
integer or float, so misreading one still parses. That is why the layout constants
below are stated once and why the tests assert decoded values against documents whose
contents are known independently.

Values are returned as `Decimal`, never `float`. Numbers stores them as IEEE-754
decimal128, so `1234.5` is exact; routing it through a binary float would introduce
rounding error into a document that never had any. See `pybers.table.cells`.

UPDATES
2026-11-30  `paragraphStyleSlot`, where a cell holds its paragraph style, for PYB-268.
2026-11-23  Every message composed by its shape's composer, for PYB-307.
2026-11-12  `cellStyleSlot` and `applySlotValue`, which fills, replaces or empties
            one slot, for PYB-265.
2026-10-22  A record's chosen format is the bit of the slot it displays with, for
            PYB-255.
2026-10-20  A date decodes as naive wall-clock time, for PYB-144.
2026-10-01  The per-kind format slots and the displayed kind, gathered here from
            the writers, so the reader can follow them, for PYB-141.
2026-09-21  The trailing-reference slots and the conditional ones, gathered here
            from the writers that each kept a copy, for PYB-17.
2026-09-21  A row's offsets are read by the row's own width flag, for PYB-17.
2026-09-16  Byte 6's chosen-format bit moved here from the writer, for PYB-83.
2026-09-10  The formula key's position is computed from the attributes a
            cell carries, for #65. Reading a fixed slot lost 416 formulas in
            one real document. See findings-09-cell-records.md.
2026-08-18  Written. Decodes numbers, currency, text, dates, booleans and durations,
            verified against measurements 11 through 14.
2026-09-03  The formula flag moved here from the writer for #41, so the one
            module documenting the record layout owns all of it.
2026-09-01  Moved the decimal128 codec out to pybers._persistence.decimal128, which
            owns the format's limits and its 16-byte form as a real type. This
            module keeps only Apple's own undocumented cell layout.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/08/18"

import datetime
import struct
from dataclasses import dataclass

from ..errors import PybersError, composeRefusal
from .decimal128 import Decimal128

# A date counts wall-clock seconds from 2001-01-01 in no zone, as PYB-218 measured.
appleEpoch: datetime.datetime = datetime.datetime(2001, 1, 1)

# Every offset is a uint16 in both layouts, and this value marks a column with no
# cell at all. An empty cell is an ABSENCE of a record, not a record holding
# nothing, so it never reaches the decoder below.
offsetWidth: int = 2
emptyOffset: int = 0xFFFF

# What an offset COUNTS varies with the row's width. A table of 255 columns or
# fewer counts bytes; a wider one counts four-byte words, which keeps the offset a
# uint16 while a row grows to Numbers' 1000-column limit. Lossless because every
# record is already four-byte aligned: measured 2026-09-06, all 9,497 offsets in
# the 46 documents that predate 45-columns-over-255 are multiples of four.
offsetUnitByte: int = 1
offsetUnitWord: int = 4

# The value begins here in every record seen. Bytes 0-11 carry the storage version,
# the type, a flags bitmask at 6-7, and four bytes whose purpose is not established.
valueOffset: int = 12
# Byte 0 of every cell record in the documents. A created record carries it too.
recordStorageVersion: int = 5

# Byte 9 of the header is a second bitmask, and this bit marks a cell backed by a
# formula. Established across the documents on 2026-09-01: in all 74 tables, a table
# declaring formulas has marked records and a table declaring none has none. The
# marked count can exceed the declared count, because the formula list is pooled,
# so a dragged formula and a merge both reuse one entry across several cells.
formulaFlagOffset: int = 9
formulaFlagBit: int = 0x02

# Byte 6 marks each slot's format a person chose rather than one Numbers decided, and
# its high bit is Text's: the Data Format inspector reads `Text` with it and
# `Automatic` without. See findings-01-values.md and findings-11-formats.md.
chosenFormatOffset: int = 6
chosenFormatBit: int = 0x80


class CellDecodeError(PybersError, RuntimeError):
    """A cell record that could not be decoded."""


@dataclass(frozen=True)
class CellRecord:
    """One decoded cell: its value, the raw type byte, and the references after it.

    `typeByte` is kept raw rather than mapped to an enum. It agrees with
    `TST.CellType` for the common types and then does not: currency is 10, which
    neither `CellType` nor `CellValueType` defines. Preserving the byte means an
    unrecognized type is carried through rather than rejected, which matters for a
    library whose first duty is not to damage documents it does not fully understand.

    `references` are the trailing uint32 values, whose presence is gated by the flags
    bitmask. They point into the table's data lists, the last one varies with the
    display format. Their individual meanings are not established, so they are kept
    as read.
    """

    column: int
    typeByte: int
    flags: int
    value: object
    references: tuple[int, ...]
    raw: bytes


def decodeCellValue(typeByte: int, body: bytes) -> tuple[object, int]:
    """Return one cell's value and the number of bytes it occupied.

    The width is returned because the trailing references start immediately after the
    value, so it is not a fixed offset. Reading them at a constant position was a real
    bug: it silently skipped two fields on every date, boolean and duration cell while
    still parsing, because what followed was also integers.

    An unrecognized type yields `None` and consumes nothing, so the record survives
    intact even when its value cannot be interpreted.
    """
    if typeByte in (2, 10):
        # 2 is a plain number, 10 is currency. Currency is a distinct type but not a
        # distinct encoding: the amount sits here identically, and which currency it
        # is belongs to the format, not the value.
        return Decimal128.fromBytes(body[:16]).value, 16
    if typeByte == 3:
        # A key into the table's STRING data list. Strings are pooled and shared
        # across cells; only the key lives in the record.
        return int.from_bytes(body[:4], "little"), 4
    if typeByte == 9:
        # Rich text: a key into the table's RICH_TEXT_PAYLOAD list rather than the
        # string list. Same four-byte shape as a plain string, and that similarity is
        # exactly what made it dangerous. Before this branch existed the width defaulted
        # to zero, so the payload key was mistaken for the first trailing reference and
        # every reference on a rich-text cell was read one slot early. It produced
        # plausible style keys pointing at the wrong styles, with nothing raising.
        return int.from_bytes(body[:4], "little"), 4
    if typeByte == 5:
        seconds = struct.unpack("<d", body[:8])[0]
        return appleEpoch + datetime.timedelta(seconds=seconds), 8
    if typeByte == 6:
        return struct.unpack("<d", body[:8])[0] != 0, 8
    if typeByte == 7:
        return datetime.timedelta(seconds=struct.unpack("<d", body[:8])[0]), 8
    return None, 0


def decodeRecord(column: int, record: bytes) -> CellRecord:
    """Decode one cell record from a row's storage buffer."""
    if len(record) < valueOffset:
        raise CellDecodeError(composeRefusal(
            f"The cell in column {column}", f"has a record of {len(record)} bytes, "
            f"shorter than its {valueOffset}-byte header",
        ))
    typeByte = record[1]
    flags = int.from_bytes(record[6:8], "little")
    value, width = decodeCellValue(typeByte, record[valueOffset:])

    referenceStart = valueOffset + width
    references = tuple(
        int.from_bytes(record[at:at + 4], "little")
        for at in range(referenceStart, len(record) - 3, 4)
    )
    return CellRecord(
        column=column,
        typeByte=typeByte,
        flags=flags,
        value=value,
        references=references,
        raw=record,
    )


# Which bits put a reference AHEAD of the formula key, so its position moves as a
# cell gains attributes. Byte 8 carries three and byte 9 one, and each is worth a
# single slot, counted rather than added, so widening either mask stays correct.
# Identified from the documents that label themselves: 0x20 is a cell style and
# 0x40 a paragraph style (98b-cell-box-styles, both keys into one styleTable), and
# 0x80 is conditional highlighting. A comment adds a
# reference BEHIND the key, which is why one does not move it.
precedingByteEightBits: int = 0xE0
precedingByteNineBit: int = 0x01
byteEightOffset: int = 8

# The rule this replaced counted 0x40 alone, fitted to documents where
# one set it. Validated by refcount reproduction across 22 formula pools: the old rule
# reproduced 11 and this reproduces all 22. Reading one slot short finds a key the
# pool does not hold, which drops the formula, and a key it does hold by accident,
# which reports the wrong one. See 47-formula-cell-attributes, where six of eight
# formulas were lost and a seventh was wrong.


def findFormulaKeySlot(record: CellRecord) -> int:
    """Return which trailing reference of a record holds its formula key."""
    if len(record.raw) <= formulaFlagOffset:
        return 0
    preceding = record.raw[byteEightOffset] & precedingByteEightBits
    alsoPreceding = record.raw[formulaFlagOffset] & precedingByteNineBit
    return preceding.bit_count() + alsoPreceding.bit_count()


def carriesFormula(record: CellRecord) -> bool:
    """Report whether a cell record is backed by a formula."""
    return (
        len(record.raw) > formulaFlagOffset
        and bool(record.raw[formulaFlagOffset] & formulaFlagBit)
    )


def findChosenBit(raw: bytes) -> int:
    """Return byte 6's bit for the slot a record shows, Text's when it specifies none.

    One bit per format slot, measured across 74,304 records in findings-11-formats.md.
    """
    displayed = findSlotValue(decodeRecord(0, raw), displayedKindSlot)
    if displayed is None or not 1 <= displayed <= len(chosenFormatBits):
        return chosenFormatBit
    return chosenFormatBits[displayed - 1]


def carriesChosenFormat(record: CellRecord) -> bool:
    """Report whether a cell record displays with a format a person chose."""
    return (
        len(record.raw) > chosenFormatOffset
        and bool(record.raw[chosenFormatOffset] & findChosenBit(record.raw))
    )


# Every trailing reference is a little-endian uint32.
referenceWidth: int = 4

# Every bit that contributes one trailing reference, in the order the references
# appear. Byte 8's low nibble specifies the value and carries none.
slotOrder: tuple[tuple[int, int], ...] = (
    *((8, bit) for bit in (0x20, 0x40, 0x80)),
    *((9, bit) for bit in (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80)),
    *((10, bit) for bit in (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80)),
)

# The slot specifying a cell's own cell style, a `styleTable` key, measured in 98b.
cellStyleSlot: tuple[int, int] = (8, 0x20)
# Holds the `styleTable` key of a cell's paragraph style, measured in 105.
paragraphStyleSlot: tuple[int, int] = (8, 0x40)

# The slot specifying a cell's conditional highlighting, and the slot caching which of
# its rules matched: the rule's index, or 15 when none did. Measured against the
# values every highlighted cell of `57-structure-refusals-base` holds.
conditionalSlot: tuple[int, int] = (8, 0x80)
matchSlot: tuple[int, int] = (9, 0x01)
noMatch: int = 15


# Which bit carries which format reference, measured across the documents: a slot is
# per format KIND rather than per cell, which is why a number and a string in one
# table put their format in different places. See findings-01-values.md.
numberFormatSlot: tuple[int, int] = (9, 0x20)
currencyFormatSlot: tuple[int, int] = (9, 0x40)
dateFormatSlot: tuple[int, int] = (9, 0x80)
durationFormatSlot: tuple[int, int] = (10, 0x01)
textFormatSlot: tuple[int, int] = (10, 0x02)
checkboxFormatSlot: tuple[int, int] = (10, 0x04)


# A format's refcount is how often its key sits in these slots, which reproduces
# every format list in the documents. The order is Numbers' own: a kind is its
# position here counted from 1, which is what `displayedKindSlot` stores.
countedFormatSlots: tuple[tuple[int, int], ...] = (
    numberFormatSlot, currencyFormatSlot, dateFormatSlot,
    durationFormatSlot, textFormatSlot, checkboxFormatSlot,
)


# Which per-kind slot a cell displays with, as a kind rather than a key: 1 number
# through 6 checkbox. In all 11,581 records the documents carry, it specifies a kind
# slot the record holds, and no refcount counts it. Read as a format key until
# `54-format-star-rating` stored 5 where no list holds a key 5.
displayedKindSlot: tuple[int, int] = (9, 0x10)

# The control a cell presents as, a `control_cell_spec_table` key. Measured against
# 11-value-types-noformats, whose five control cells carry keys 1 to 5 in the order
# the table lists them and whose plain cells carry no such slot. A control describes
# the value it was built for, so it does not survive that value being replaced: a
# star rating left on a cell that became text makes Numbers present text as stars.
controlSlot: tuple[int, int] = (9, 0x04)


# Byte 6's chosen bit for each slot of `countedFormatSlots`, in its order.
chosenFormatBits: tuple[int, ...] = (0x01, 0x02, 0x08, 0x04, 0x80, 0x20)


def listReferenceSlots(raw: bytes) -> list[tuple[int, int]]:
    """Return the slots a record's trailing references fill, in their order."""
    return [(at, bit) for at, bit in slotOrder if raw[at] & bit]


def findSlotValue(record: CellRecord, slot: tuple[int, int]) -> int | None:
    """Return the reference one slot of a record holds, or None when it is empty."""
    slots = listReferenceSlots(record.raw)
    if slot not in slots:
        return None
    return int(record.references[slots.index(slot)])


def patchSlotValue(raw: bytes, slot: tuple[int, int], value: int) -> bytes:
    """Return a record with one filled slot holding a different reference."""
    slots = listReferenceSlots(raw)
    at = len(raw) - (len(slots) - slots.index(slot)) * referenceWidth
    encoded = value.to_bytes(referenceWidth, "little")
    return raw[:at] + encoded + raw[at + referenceWidth:]


def applySlotValue(raw: bytes, slot: tuple[int, int], value: int | None) -> bytes:
    """Return a record whose slot holds a reference, or holds none when it is None."""
    slots = listReferenceSlots(raw)
    start = len(raw) - len(slots) * referenceWidth
    held = {
        each: raw[start + index * referenceWidth:][:referenceWidth]
        for index, each in enumerate(slots)
    }
    header = bytearray(raw[:start])
    at, bit = slot
    if value is None:
        held.pop(slot, None)
        header[at] &= ~bit
    else:
        held[slot] = value.to_bytes(referenceWidth, "little")
        header[at] |= bit
    return bytes(header) + b"".join(held[each] for each in slotOrder if each in held)


def chooseOffsetUnit(hasWideOffsets: bool, tileUsesWideRows: bool) -> int:
    """Return what one row's offsets count, which the row's own flag decides.

    `TileRowInfo.has_wide_offsets` is the row's, `Tile.should_use_wide_rows` the
    tile's. **The tile's flag does not describe the rows already in it**: a table
    grown to 65,536 rows had it set on a tile whose rows kept byte offsets,
    measured 2026-09-21 in `58-buckets-at-limit`, and reading those as words put
    every record past the end of its buffer. The tile's flag is kept in the call
    so that every caller still specifies both.
    """
    del tileUsesWideRows
    return offsetUnitWord if hasWideOffsets else offsetUnitByte


def decodeRow(
    cellOffsets: bytes, storageBuffer: bytes, offsetUnit: int
) -> list[CellRecord]:
    """Decode every populated cell in one row.

    The offsets array holds one slot per addressable column, most of them marked
    empty. A record runs from its own offset to the next populated one, so the
    offsets must be walked in column order for the boundaries to be right. The
    slot count is taken from the array itself rather than from a rule, since the
    two layouts size it differently and both sizes are already written down here.
    """
    count = len(cellOffsets) // offsetWidth
    unpacked = struct.unpack(
        f"<{count}H", cellOffsets[:count * offsetWidth]
    )
    populated = [
        (column, at * offsetUnit)
        for column, at in enumerate(unpacked)
        if at != emptyOffset
    ]

    beyond = [column for column, at in populated if at >= len(storageBuffer)]
    if beyond:
        raise CellDecodeError(composeRefusal(
            f"{len(beyond)} of {len(populated)} cell offsets", f"fall outside the "
            f"{len(storageBuffer)}-byte storage buffer, the first at column "
            f"{beyond[0]}, counted in units of {offsetUnit} bytes",
        ))

    records: list[CellRecord] = []
    for index, (column, at) in enumerate(populated):
        end = (
            populated[index + 1][1]
            if index + 1 < len(populated)
            else len(storageBuffer)
        )
        records.append(decodeRecord(column, storageBuffer[at:end]))
    return records



def buildEmptyRecord() -> bytes:
    """Return the record of a cell holding nothing, for a format to be placed in.

    The bare header Numbers stores for an empty cell it formatted, measured in
    `19-formula-dragged` `B2`, whose format slot and displayed kind follow.
    """
    header = bytearray(valueOffset)
    header[0] = recordStorageVersion
    return bytes(header)
