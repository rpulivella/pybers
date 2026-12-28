# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Selecting any sheet, table, range or cell one way, in the manner of CSS.

A selector is text, `Budget::Q*[kind=number]`, and the frozen `Selector` it parses
to. One resolver reads it relative to a document, a sheet or a table, and returns a
tuple of references. Matching is apart from acting: a selection changes
nothing, and each action states which selections it accepts.
"""

from pybers.addressing.ranges import SelectionMatch
from pybers.selection.selector import (
    Selector,
    SelectorError,
    SelectorLike,
    findStatedPart,
)

__all__ = [
    "SelectionMatch",
    "Selector",
    "SelectorError",
    "SelectorLike",
    "findStatedPart",
]
