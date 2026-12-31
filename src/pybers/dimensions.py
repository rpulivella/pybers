# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
How large a part is, and the contract every part with a size keeps.

A part computes its own dimensions, from what it holds and the width it is given, and a
part holding others asks each of them. `SupportsDimensions` names that contract for the
type checker, and a closed family declares it abstract on its base, so a member that
does not state its size fails the import.

A size pybers cannot know is `UNDETERMINED` and passes upward as it is, never replaced
by an estimate. Each axis is known apart: text on one line has a height whatever its
width, and a fixed line height holds whatever character it draws.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Protocol

from pybers.absence import UNDETERMINED

if TYPE_CHECKING:
    from pybers.style.typography import DocumentStyles, ParagraphStyleApplied


@dataclass(frozen=True, slots=True)
class Dimensions:
    """The width and height a part takes, in points, each known or not on its own."""

    width: Decimal | UNDETERMINED
    height: Decimal | UNDETERMINED


@dataclass(frozen=True, slots=True)
class DimensionsContext:
    """What a part sits in: the document's styles, the width left, and its text's style.

    A `width` of None leaves text on one line. `paragraphStyle` is the one its holder
    gives text, which sizes a part holding none of its own, such as a control.
    """

    styles: DocumentStyles
    width: Decimal | None = None
    paragraphStyle: ParagraphStyleApplied | None = None


class SupportsDimensions(Protocol):
    """A part that computes its own size."""

    def dimensionsComputed(self, context: DimensionsContext) -> Dimensions:
        """Return the size this part takes in its context."""


__all__ = ["Dimensions", "DimensionsContext", "SupportsDimensions"]
