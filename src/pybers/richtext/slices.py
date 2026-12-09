# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""A slice of a cell's text: what a caller chooses, in Python characters.

`3:7` is the text a `:slice(3:7)` selector holds, as Python writes `text[3:7]`.
"""

import re

from pybers.errors import PybersError, composeRejection

slicePattern: re.Pattern[str] = re.compile(r"(-?\d+)?:(-?\d+)?")
# The selector forms narrowing a cell to part of its text.
sliceMarker: str = "slice"
textMarker: str = "text"
# A CSS escape: a hex code point and one optional space, or any character itself.
cssEscape: re.Pattern[str] = re.compile(r"\\(?:([0-9a-fA-F]{1,6}) ?|(.))", re.DOTALL)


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


def parseSliceText(text: str) -> str:
    """Return the text a `:text("…")` argument holds, each CSS escape read.

    The inverse of `formatSliceText`, so `\\A` is a line feed and `\\"` a quote.
    """
    stripped = text.strip()
    if len(stripped) < 2 or stripped[0] != '"' or stripped[-1] != '"':
        raise RichTextError(composeRejection(
            f"The text {text!r}", "is not quoted",
            'Write it as CSS quotes a string, such as `"ipsum"`',
        ))
    inner = stripped[1:-1]
    if re.search(r'(?<!\\)(?:\\\\)*"', inner):
        raise RichTextError(composeRejection(
            f"The text {text!r}", "holds a quote that is not escaped",
            'Write it as `\\"`',
        ))
    return cssEscape.sub(
        lambda found: chr(int(found[1], 16)) if found[1] else found[2], inner
    )


def findTextOccurrences(
    text: str, wanted: str, ignoreCase: bool = False
) -> list[tuple[int, int]]:
    """Return where each occurrence of `wanted` sits in text, left to right, apart.

    Ignoring case compares each character casefolded where that keeps its length, so
    every offset stays one in the text.
    """
    if not wanted:
        raise RichTextError(composeRejection(
            "The text sought", "is empty", "Give at least one character"
        ))
    haystack, needle = text, wanted
    if ignoreCase:
        haystack = "".join(
            folded if len(folded := each.casefold()) == 1 else each for each in text
        )
        needle = "".join(
            folded if len(folded := each.casefold()) == 1 else each for each in wanted
        )
    found: list[tuple[int, int]] = []
    start = haystack.find(needle)
    while start >= 0:
        found.append((start, start + len(needle)))
        start = haystack.find(needle, start + len(needle))
    return found


def resolveTextSlice(
    textSlice: slice, text: str, place: str | None = None
) -> tuple[int, int]:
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
                place or f"The text slice {formatTextSlice(textSlice)}",
                f"reaches outside the cell's text of {length} characters",
            ))
        ends.append(position)
    start, stop = ends
    if start >= stop:
        raise RichTextError(composeRejection(
            place or f"The text slice {formatTextSlice(textSlice)}",
            "selects no characters",
            "Give an end after its start",
        ))
    return start, stop


__all__ = [
    "RichTextError", "findTextOccurrences", "formatSliceText", "formatTextSlice",
    "parseSliceText", "parseTextSlice", "resolveTextSlice", "sliceMarker", "textMarker",
]
