# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""The one place a Python character offset and a UTF-16 code unit offset convert.

A run table counts UTF-16 code units, and a caller counts characters, so the two
differ at every astral character (findings-04-text.md).
"""

from pybers.errors import composeRejection
from pybers.richtext.slices import RichTextError


def toCodeUnitOffset(text: str, offset: int) -> int:
    """Return how many UTF-16 code units the first `offset` characters of text take."""
    return offset + sum(ord(each) > 0xFFFF for each in text[:offset])


def toCharacterOffset(text: str, units: int) -> int:
    """Return how many characters of text the first `units` UTF-16 code units hold.

    A count ending inside an astral character's surrogate pair is a fault in what
    stored it, so it is rejected rather than rounded.
    """
    counted = 0
    for position, each in enumerate(text):
        if counted == units:
            return position
        counted += 2 if ord(each) > 0xFFFF else 1
        if counted > units:
            raise RichTextError(composeRejection(
                f"A run boundary at code unit {units}",
                "falls inside an astral character's surrogate pair",
            ))
    if counted == units:
        return len(text)
    raise RichTextError(composeRejection(
        f"A run boundary at code unit {units}",
        f"lies beyond the text's {counted} code units",
    ))


__all__ = ["toCharacterOffset", "toCodeUnitOffset"]
