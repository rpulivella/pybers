#!/usr/bin/env python3
"""\
The parts relying on a named style or a font, as `document.dependentsFind` returns them.

A dependent falls back rather than breaks when what it relies on goes, as a removed
style's dependents take its replacement. One formatter writes each as a person reads
it, so a refusal and `pybers show` name a dependent alike.

UPDATES
2026-12-01  Written for PYB-268.
"""
from __future__ import annotations

__author__ = "Richard P Ulivella"
__copyright__ = "Copyright 2026 Richard P Ulivella"
__license__ = "Apache-2.0"
__version__ = "0.1.0"
__email__ = "pybers@richardulivella.com"
__status__ = "Development"
__date__ = "2026/12/01"

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from pybers.addressing.ranges import SelectionMatch


class PartDependentKind(StrEnum):
    """What kind of part relies on a named style or a font."""

    NAMED_STYLE = "named-style"
    CELL = "cell"
    TEXT_RUN = "text-run"
    TABLE = "table"
    TABLE_PRESET = "table-preset"
    THEME = "theme"
    TEXT_BOX = "text-box"
    UNREADABLE = "unreadable"


@dataclass(frozen=True, slots=True)
class PartDependent:
    """One part relying on a named style or a font.

    `reference` is the part's, or the cell holding a run of text, and None where no
    reference reaches it. `excerpt` is a text box's opening text.
    """

    kind: PartDependentKind
    reference: SelectionMatch | None = None
    excerpt: str | None = None


@dataclass(frozen=True, slots=True)
class FontDependents:
    """A font a document's styles state, by its PostScript name, and its dependents."""

    font: str
    dependents: tuple[PartDependent, ...]


def formatPartDependent(dependent: PartDependent) -> str:
    """Return a dependent as a person reads it, `a run of text in Q3::Costs::C2`."""
    match dependent.kind:
        case PartDependentKind.TEXT_RUN:
            return f"a run of text in {dependent.reference}"
        case PartDependentKind.TABLE:
            return f"the table {dependent.reference}"
        case PartDependentKind.TABLE_PRESET:
            return "the theme's table preset"
        case PartDependentKind.THEME:
            return "the theme's captions"
        case PartDependentKind.TEXT_BOX:
            return f"the text box reading {dependent.excerpt!r}"
        case PartDependentKind.UNREADABLE:
            return "a part pybers cannot read"
        case _:
            return str(dependent.reference)


def formatPartDependents(dependents: Sequence[PartDependent]) -> list[str]:
    """Return each dependent as a person reads it, the unreadable ones counted once."""
    named = list(dict.fromkeys(
        formatPartDependent(each) for each in dependents
        if each.kind is not PartDependentKind.UNREADABLE
    ))
    others = sum(each.kind is PartDependentKind.UNREADABLE for each in dependents)
    if others == 1:
        named.append("another part of the document")
    elif others:
        named.append(f"{others} other parts of the document")
    return named


__all__ = [
    "FontDependents",
    "PartDependent",
    "PartDependentKind",
    "formatPartDependent",
    "formatPartDependents",
]
