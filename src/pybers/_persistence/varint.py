# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Base-128 varints, the length prefix two unrelated layers of this format both use.

A raw Snappy block opens with one stating its uncompressed length, and an IWA
archive stream prefixes every `ArchiveInfo` with one. The two have nothing else in
common, so this module belongs to neither, and a varint running past the end of an
archive stream raises `VarintError` rather than naming the Snappy codec.

The encoding is protobuf's own, seven bits of payload per byte with the top bit
marking continuation, little-endian.
"""

from ..errors import PybersError, composeRejection

# A varint carrying more than this many value bits is a misread rather than a large
# number, since nothing in this format needs a 64-bit length.
maximumShift: int = 63


class VarintError(PybersError, RuntimeError):
    """A varint that could not be read, or a value that cannot be written as one."""


def readVarint(data: bytes, offset: int) -> tuple[int, int]:
    """Read one base-128 varint, returning its value and the offset after it.

    The offset comes back because a varint has no fixed width, so the caller cannot
    know where the next field starts without being told.
    """
    value = 0
    shift = 0
    while True:
        if offset >= len(data):
            raise VarintError(
                composeRejection("The varint", "runs past the end of the buffer")
            )
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, offset
        shift += 7
        if shift > maximumShift:
            raise VarintError(composeRejection("The varint", "is longer than 64 bits"))


def writeVarint(value: int) -> bytes:
    """Encode a non-negative integer as a base-128 varint.

    The inverse of `readVarint`, and kept beside it so the two cannot drift.
    """
    if value < 0:
        raise VarintError(composeRejection(
            f"The value {value}", "is negative, and a varint carries none"
        ))
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
            continue
        out.append(byte)
        return bytes(out)
