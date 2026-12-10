# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
What one font can draw, named as a style states it: features, stylistic sets, numerals.
"""

from dataclasses import dataclass

from pybers.absence import UNDETERMINED
from pybers.style.typography import FontVariantEntry, FontVariantValue


@dataclass(frozen=True, slots=True)
class TypefaceStyleset:
    """One stylistic set a font carries, by its number and the name the font gives it.

    `name` is None where the font names none, as Numbers' Typography panel then lists
    the set by its number alone.
    """

    number: int
    name: str | None


@dataclass(frozen=True, slots=True)
class TypefaceFeatures:
    """The features a font can draw, as Numbers' Typography panel offers them.

    `numerals` holds each numeral case and spacing the font draws, leaving out a case
    no feature decides, and `casePunctuationRaised` whether its `case` feature raises
    punctuation, None where it has no `case`. Either is `UNDETERMINED` where only AAT
    tables decide it.
    """

    fontVariant: tuple[FontVariantEntry, ...]
    stylesets: tuple[TypefaceStyleset, ...]
    numerals: tuple[tuple[FontVariantValue, ...], ...] | UNDETERMINED
    casePunctuationRaised: bool | UNDETERMINED | None


__all__ = ["TypefaceFeatures", "TypefaceStyleset"]
