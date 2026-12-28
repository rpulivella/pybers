# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
A table's identity, by which every formula in a document finds it.

Its text is four 32-bit words in hexadecimal, the lowest first, as a formula specifies a
table. Every other form of it is written from its value here, and read back to it.
"""

import re
import uuid

from pybers.addressing.text import ReferenceError
from pybers.errors import composeRejection

identityPattern: re.Pattern[str] = re.compile(r"[0-9a-f]{32}")
wordShifts: tuple[int, ...] = (0, 32, 64, 96)
wordDigits: int = 8
# A new table's owner identity leaves its low byte clear, because Numbers derives each
# of a table's owners by adding the owner's kind to it, and the kinds reach 35.
ownerBaseMask: int = ~0xFF


def formatTableIdentity(value: int) -> str:
    """Return a table identity's text, which `parseTableIdentity` reads back."""
    return "".join(f"{value >> shift & 0xFFFFFFFF:08x}" for shift in wordShifts)


def parseTableIdentity(identity: str) -> int:
    """Return the 128-bit value a table identity's text writes, rejecting any other."""
    if identityPattern.fullmatch(identity) is None:
        raise ReferenceError(composeRejection(
            f"The table identifier {identity!r}", "is not 32 hexadecimal digits",
            "Omit it for a new one",
        ))
    return sum(
        int(identity[at * wordDigits:(at + 1) * wordDigits], 16) << shift
        for at, shift in enumerate(wordShifts)
    )


def formatTableUuid(identity: str) -> str:
    """Return the canonical UUID a table's `table_id` spells its identity as.

    **`table_id` is how Numbers finds a table's calculation-engine owners.** A table
    carrying any other value is re-identified on open: Numbers mints a fresh owner
    family, drops every dependency tile, and the formulas in it are never evaluated.
    Measured 2026-09-16 for PYB-86, see findings-10-creation.md.
    """
    value = parseTableIdentity(identity)
    return str(uuid.UUID(bytes=value.to_bytes(16, "little"))).upper()


def buildTableIdentity() -> str:
    """Return a fresh table identity.

    Built from the version 4 UUID's bytes in file order, which is how every table
    identity Numbers writes reads. Measured 2026-09-15, findings-10-creation.md.
    """
    return formatTableIdentity(
        int.from_bytes(uuid.uuid4().bytes, "little") & ownerBaseMask
    )


__all__ = [
    "buildTableIdentity", "formatTableIdentity", "formatTableUuid",
    "parseTableIdentity",
]
