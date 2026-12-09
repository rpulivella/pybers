# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A slice of a cell's text: what a caller chooses, in Python characters.

`3:7` is the text a `:slice(3:7)` selector holds, as Python writes `text[3:7]`.
"""

import re

from pybers.errors import PybersError, composeRejection

slicePattern: re.Pattern[str] = re.compile(r"(-?\d+)?:(-?\d+)?")


class RichTextError(PybersError, ValueError):
    """A slice of a cell's text is malformed, or reaches outside the text."""


def parseTextSlice(text: str) -> slice:
    """Return the slice `3:7` specifies, either end omitted as Python omits it."""
    found = slicePattern.fullmatch(text.strip())
    if found is None:
        raise RichTextError(composeRejection(
            f"The text slice {text!r}", "is not a start and an end",
            "Write it as Python slices text, such as `3:7`",
        ))
    start, end = found.groups()
    return slice(
        None if start is None else int(start), None if end is None else int(end)
    )


def formatTextSlice(textSlice: slice) -> str:
    """Return a slice as the text `parseTextSlice` reads back."""
    start = "" if textSlice.start is None else str(textSlice.start)
    end = "" if textSlice.stop is None else str(textSlice.stop)
    return f"{start}:{end}"


def formatSliceText(text: str) -> str:
    """Return text quoted as `:text("…")` reads it, a break escaped as CSS escapes it.

    A line feed is `\\A` and a line separator `\\2028`, followed by a space where a
    hex digit comes next, so the text stays on one line.
    """
    shown = []
    for position, each in enumerate(text):
        if each in '"\\':
            shown.append(f"\\{each}")
        elif each in "\n\u2028":
            following = text[position + 1:position + 2]
            gap = " " if following and following in "0123456789abcdefABCDEF " else ""
            shown.append(f"\\{ord(each):X}{gap}")
        else:
            shown.append(each)
    return '"' + "".join(shown) + '"'


def resolveTextSlice(textSlice: slice, text: str) -> tuple[int, int]:
    """Return a slice's start and end in `text`, a negative one counted from its end.

    Rejected where it reaches outside the text, selects no character, or steps,
    rather than clipped as Python clips, since a clipped slice would style characters
    the caller did not choose.
    """
    if not isinstance(textSlice, slice):
        raise RichTextError(composeRejection(
            f"A {type(textSlice).__name__}", "is not a slice of text",
            "Give a `slice`, such as `slice(3, 7)`",
        ))
    if textSlice.step not in (None, 1):
        raise RichTextError(composeRejection(
            f"The text slice {textSlice}", "steps over characters",
            "Give a slice with no step",
        ))
    length = len(text)
    ends = []
    for end, default in ((textSlice.start, 0), (textSlice.stop, length)):
        if isinstance(end, bool) or not isinstance(end, int | None):
            raise RichTextError(composeRejection(
                f"The text slice {textSlice}", "has an end that is not an int",
            ))
        position = default if end is None else end + length if end < 0 else end
        if not 0 <= position <= length:
            raise RichTextError(composeRejection(
                f"The text slice {formatTextSlice(textSlice)}",
                f"reaches outside the cell's text of {length} characters",
            ))
        ends.append(position)
    start, stop = ends
    if start >= stop:
        raise RichTextError(composeRejection(
            f"The text slice {formatTextSlice(textSlice)}", "selects no characters",
            "Give an end after its start",
        ))
    return start, stop


__all__ = [
    "RichTextError", "formatSliceText", "formatTextSlice", "parseTextSlice",
    "resolveTextSlice",
]
